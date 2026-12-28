#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
爬虫核心：LaGouSpider（原始目标是拉勾网，2017 年的接口）。

一页/一家公司/一个职位的爬取流程：
    公司列表 JSON  ->  逐个公司
        -> 数据库查公司是否已存在
            -> 不存在：请求公司详情页 HTML，用 XPath 提取简介/官网
        -> 请求该公司的职位列表 JSON  ->  逐个职位
            -> 用 Redis 集合按职位 URL 去重
            -> 新职位：请求职位详情页 HTML，用 XPath 提取职位描述
    每一步产出的 dict 都通过 yield 交给上层进程放进队列。

每个 HTTP 请求都会经过 _request()，它负责“限速”和“遇到频繁提示时重试”。
"""

import requests
import time
import re
import json
import random
import logging
from lxml import etree
from html import unescape
from .dbop import SqlOperator, Dupefilter
from .config import UA


class LaGouSpider(object):
    """拉勾网爬虫。"""

    def __init__(self):
        # 需要指定cookie，否则会出错
        # 复制一份公共 UA（请求头），再加上拉勾专用的 Referer 和 Cookie
        # Referer：告诉服务器“我是从哪个页面点进来的”，更接近真实浏览器行为
        self.headers = UA.copy()
        self.headers.update({
            'Referer': 'https://www.lagou.com/gongsi/',
            # Cookie 是老代码写死的（2017 年浏览器登录后的会话信息），现在早已失效
            'Cookie': 'user_trace_token=20170912104426-9ba6e9c6-3053-45fd-9025-681bef8b0c8f; '
                      'LGUID=20170916191219-e783b163-9acf-11e7-952a-525400f775ce; '
                      'index_location_city=%E6%B7%B1%E5%9C%B3; TG-TRACK-CODE=index_search; '
                      '_gid=GA1.2.1386711592.1505703954; _ga=GA1.2.351899359.1505560343; '
                      'Hm_lvt_4233e74dff0ae5bd0a3d81c6ccf756e6=1505560343,1505703955; '
                      'Hm_lpvt_4233e74dff0ae5bd0a3d81c6ccf756e6=1505703988; '
                      'LGRID=20170918110627-5c595dd3-9c1e-11e7-9196-5254005c3644; '
                      'JSESSIONID=ABAAABAAAIAACBIF3290756E031DCE7CCEA3986CB372F49; '
                      'SEARCH_ID=d30eb13562344eb9b5f6b8f05eb2cefc'
        })
        self.logger = logging.getLogger('root')
        # 同一爬虫连续请求的最短间隔（秒）：两次请求至少隔 7 秒，防止请求太快被封
        self.request_sleep = 7
        # 用于记录最近一次请求的时间戳（初始为 0，第一次请求不用等待）
        self._time_recode = 0
        # 去重器：连接 Redis，用来记录已经爬过的职位 URL
        self._redis = Dupefilter()
        # 数据库查询工具：用来判断某家公司是否已经入库
        self._sql = SqlOperator()

    def crawl(self):
        """
        主爬取流程（生成器）：每 yield 一次产出一条 company 或 job 消息 dict。

        生成器说明：
            yield 会“暂停”函数并把 dict 交给调用方（SpiderProcess 里的 for 循环），
            调用方处理完（放入队列）后再继续下一次迭代，从而边爬边交数据。
        """
        page = 1  # 公司列表从第 1 页开始
        while True:
            # 请求第 page 页的公司列表（返回 JSON 里的 result 列表）
            companies = self._get_company_data(page)
            # 没有公司了（爬到最后一页 / 接口没数据）就结束整个爬取
            if not companies:
                return True
            for c in companies:  # 逐个公司处理
                # 解析公司：返回 (公司dict或None, 已存在时的company_id)
                result, company_id = self._parse_company_data(c)
                # yield 一条公司消息：
                #   新公司 -> 完整 dict（WriterProcess 会新建 Company）
                #   已存在 -> 只有 {'type': 'company', 'company_id': id}（WriterProcess 只更新游标）
                yield result if result else {'type': 'company', 'company_id': company_id}
                job_page = 1  # 该公司的职位列表从第 1 页开始
                counter = 0   # 已处理的职位数
                # 每个公司的职位只随机爬前N个
                total = random.randint(5, 30)  # 随机 5~30 个，避免每次行为完全一样
                while counter < total:
                    # 请求该公司第 job_page 页的职位列表
                    jobs = self._get_job_data(c['companyId'], job_page)
                    if not jobs:
                        break  # 该页没数据（职位爬完了）就停止这家公司
                    for j in jobs:
                        job_result = self._parse_job_data(j)
                        counter += 1
                        if not job_result:
                            # 返回 None 说明职位已爬过（Redis 去重命中），
                            # 把 counter 直接设为 total 提前结束这家公司剩余职位的抓取
                            counter = total
                            break
                        # 产出职位消息，交给写库进程
                        yield job_result
                    job_page += 1  # 下一页
            page += 1  # 下一页公司

    def _get_company_data(self, page):
        """拉取公司列表 JSON 的第 page 页，返回列表（列表里的元素是原始 JSON 字典）。"""
        url = 'https://www.lagou.com/gongsi/0-0-0.json'
        params = {'first': 'false', 'pn': page, 'sortField': 0, 'havemark': 0}
        resp = self._request('post', url, data=params)
        # 解析详情页的编号，进一步分析详情页
        # json.loads 把 JSON 字符串转成 Python 字典；如果返回的不是 JSON（比如验证码/WAF 网页）这里会崩溃
        resp_data = json.loads(resp.text)
        return resp_data['result']

    def _get_job_data(self, company_id, page):
        """拉取某家公司职位列表的第 page 页（每页 10 条）。"""
        job_url = 'https://www.lagou.com/gongsi/searchPosition.json'
        job_params = {'companyId': company_id, 'pageNo': page,
                      'positionFirstType': '全部', 'pageSize': 10, 'schoolJob': 'false'}
        job_resp = self._request('post', job_url, data=job_params)
        job_resp_data = json.loads(job_resp.text)
        # 按接口返回的嵌套结构一层层取到职位列表
        return job_resp_data['content']['data']['page']['result']

    def _parse_company_data(self, data):
        """
        解析一家公司（列表页给的基本信息 + 详情页补充的简介/官网）。
        返回值: (result, company_id)
            result     —— 新公司时为包含所有字段的 dict；已存在时为 {}
            company_id —— 数据库中已存在时为该 id，否则为 None
        """
        result = dict()
        # 公司详情页地址，由列表数据里的 companyId 拼出来
        detail_url = 'https://www.lagou.com/gongsi/%s.html' % data['companyId']
        # 先按公司简称查数据库：如果已存在，就不爬详情页了，避免重复请求
        company_id = self._sql.get_company_id(data['companyShortName'])
        if not company_id:
            # 新公司：从列表接口的 JSON 里提取字段
            result = {
                'type': 'company',
                'name': data['companyShortName'],
                'description': data['companyFeatures'],
                # 行业领域可能有多个，用逗号隔开，只取第一个
                'field': data['industryField'].split(',')[0],
                'finance_stage': data['financeStage'],
                'address': data['city'],
                'logo': 'https://www.lgstatic.com/thumbnail_300x300/' + data['companyLogo']
            }
            # 再请求详情页，把 details（公司详情）和 website（官网）合并进来
            result.update(self._parse_company_detail(detail_url))
        return result, company_id

    def _parse_job_data(self, data):
        """
        解析一个职位：先去重，未爬过则请求详情页补职位描述。
        返回职位 dict；如果 URL 已在 Redis 集合里（爬过），返回 None。
        """
        detail_url = 'https://www.lagou.com/jobs/%s.html' % data['positionId']
        # Dupefilter.add：SADD 返回 0 表示集合里已有该 URL -> 说明爬过了，直接跳过
        if not self._redis.add(detail_url):
            return None
        # 从职位列表 JSON 里取字段
        job_result = {
            'type': 'job',
            'name': data['positionName'],
            # 薪资是 "15k-25k" 这样的字符串，WriterProcess 里再拆成两个整数
            'salary': data['salary'],
            'city': data['city'],
            'exp': data['workYear'],              # 工作年限要求
            'education': data['education'],       # 学历要求
            # 福利标签列表用中文逗号拼成一个字符串
            'treatment': '，'.join(data['companyLabelList']),
            # 职位亮点：把空白/顿号/分号统一替换成英文逗号
            'tags': re.sub(r'[\s、;]', ',', data['positionAdvantage']),
        }
        # 请求详情页补充职位描述 description
        job_result.update(self._parse_job_detail(detail_url))
        return job_result

    def _parse_company_detail(self, detail_url):
        """请求公司详情页 HTML，用 XPath 提取公司详情和官网地址。"""
        resp = self._request('get', detail_url)
        # apparent_encoding：根据内容自动猜测编码（页面可能是 utf-8 也可能是 gbk）
        resp.encoding = resp.apparent_encoding
        # etree.HTML 把 HTML 文本解析成一棵可查询的节点树
        html = etree.HTML(resp.text)
        # XPath：找 class="company_main" 的 div 下的 h1/a 的文字（公司名），
        # 用来判断是不是正常页面（反爬/错误页没有这个元素）
        name = html.xpath('//div[@class="company_main"]/h1/a/text()')
        # 这里最好先判断一下，以免没提取到出现异常
        if not name:
            # 没取到，认为请求到了错误/验证页面：等 30 秒递归重试（没有次数上限，可能死循环）
            self.logger.debug('请求到错误页面')
            time.sleep(30)
            return self._parse_company_detail(detail_url)
        # 返回的键必须包含这些，否则写入会报错
        supply = {
            # 取 class="company_content" 的 span 节点，转回字符串后去掉首尾标签与换行/空格
            'details': unescape(str(etree.tostring(html.xpath(
                '//span[@class="company_content"]')[0]), encoding='utf8')).replace(
                '<span class="company_content">', '').replace('\n', '').replace('\xa0', ''),
            # 取公司信息区第一个 a 标签的 href 作为官网，去掉 ? 后面的参数
            'website': html.xpath('//div[@class="company_main"]/a[1]/@href')[0].split('?')[0],
        }
        return supply

    def _parse_job_detail(self, url):
        """请求职位详情页 HTML，用 XPath 提取职位描述。"""
        resp = self._request('get', url)
        resp.encoding = resp.apparent_encoding
        html = etree.HTML(resp.text)
        # 正常职位页有 class="name" 的 span（职位名）；取不到说明是错误/验证页面
        title = html.xpath('//span[@class="name"]/text()')
        if not title:
            self.logger.debug('请求到错误页面')
            time.sleep(30)
            return self._parse_job_detail(url)  # 递归重试（同样没有次数上限）
        supply = {
            # XPath：id="job_detail" 的 dd 下第 2 个 dd 里的 div —— 职位描述正文
            'description': unescape(str(etree.tostring(
                html.xpath('//*[@id="job_detail"]/dd[2]/div')[0]), encoding='utf8')).replace(
                '<span class="company_content">', '').replace('\n', '').replace('\xa0', '')
        }
        return supply

    def _request(self, method='get', url=None, encoding=None, **kwargs):
        """
        统一发 HTTP 请求的封装，核心是“限速”和“被提示频繁时等待重试”。

        参数:
            method  —— 'get' 或 'post'（用 getattr(requests, method) 动态调用）
            url     —— 请求地址
            encoding—— 可选，强制设置响应编码
            **kwargs —— 透传给 requests 的其他参数（如 data、params、headers）
        """
        while True:  # 只有在响应包含“频繁”时才 continue 重试
            # 没有指定头部则使用默认头部（含 UA、Referer、Cookie）
            if not kwargs.get('headers'):
                kwargs['headers'] = self.headers
            # 随机生成系数对间隔产生变化：0.8 ~ 1.2 倍，避免请求节奏太规律被识别
            rand_multi = random.uniform(0.8, 1.2)
            # 距离上次请求的间隔
            interval = time.time() - self._time_recode
            # 如间隔小于最短间隔，则进行等待
            if interval < self.request_sleep:
                time.sleep((self.request_sleep - interval) * rand_multi)
            # requests.get(...) 或 requests.post(...)
            resp = getattr(requests, method)(url, **kwargs)
            # 请求完重新记录时间戳
            self._time_recode = time.time()
            if encoding:
                resp.encoding = encoding
            # 网站返回“请求过于频繁”时，等 20 秒后重新请求
            if '频繁' in resp.text:
                self.logger.debug('请求频繁重试')
                time.sleep(20)
            else:
                break
        return resp
