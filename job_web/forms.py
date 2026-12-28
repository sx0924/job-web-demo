# -*- coding: utf-8 -*-
"""
表单定义（WTForms + Flask-WTF）。

每个表单类对应页面上的一组输入：
    - 类属性  = 表单字段（StringField 文本框、PasswordField 密码框、SelectField 下拉框...）
    - validators = 校验规则列表（如 DataRequired 必填、Length 长度、Email 邮箱格式）
    - validate_<字段名>(self, field) 方法：WTForms 会自动调用它做自定义校验，
      抛 ValidationError 时校验失败并显示错误信息
    - create_xxx()/update_xxx()/upload_xxx()：校验通过后执行业务（写库/保存文件）

Flask-WTF 还负责 CSRF 防护：表单渲染时会自动带一个 csrf_token 隐藏字段，
提交时自动校验，防跨站请求伪造。
"""

from flask_ckeditor import CKEditorField
from flask_wtf import FlaskForm
from flask_login import current_user
from flask_wtf.file import FileField, FileRequired, FileAllowed
from wtforms import IntegerField, PasswordField, SelectField, \
    StringField, SubmitField, TextAreaField, ValidationError, BooleanField
from wtforms.validators import Email, EqualTo, Regexp, Length, URL, DataRequired
from .models import User, Company, db, Job, FINANCE_STAGE, FIELD, EDUCATION, EXP
# 上传集合对象定义在 app.py（模块级全局变量），这里直接引用
from .app import uploaded_resume, uploaded_logo
import time
import random
import hmac


class RegisterUserForm(FlaskForm):
    """个人用户注册表单。"""
    # 邮箱：必填 + 必须是合法邮箱格式（WTForms 3 需要安装 email_validator 包）
    email = StringField('邮箱', validators=[DataRequired(message='请填写内容'),
                                          Email(message='请输入合法的email地址')])
    # 密码：必填 + 长度 6~24 + 正则（英文开头，可跟字母/数字/下划线）
    password = PasswordField('密码', validators=[DataRequired(message='请填写密码'),
                                               Length(6, 24, message='须在6～24个字符之间'),
                                               Regexp(r'^[a-zA-Z]+\w+', message='仅限使用英文、数字、下划线，并以英文开头')])
    # 重复密码：EqualTo('password') 表示必须和 password 字段一致
    repeat_password = PasswordField('重复密码', validators=[DataRequired(message='请填写密码'),
                                                        EqualTo('password', message='两次密码不一致')])
    # 姓名：必填，长度 2~8
    name = StringField('姓名', validators=[DataRequired(message='请填写内容'),
                                         Length(2, 8, message='须在2～8个字符之间')])
    submit = SubmitField('提交')

    def validate_email(self, field):
        """自定义邮箱校验：个人表和企业表里都不能已存在这个邮箱。"""
        if User.query.filter_by(email=field.data).first() or \
                Company.query.filter_by(email=field.data).first():
            raise ValidationError('邮箱已被其他账号使用')

    def create_user(self):
        """校验通过后调用：创建 User 对象并写入数据库。"""
        user = User()
        user.name = self.name.data
        user.email = self.email.data
        user.password = self.password.data  # setter 自动加密
        # 手动指定很大的 id：当前时间戳 × 1e8（与 company 自增 id 区分开）
        user.id = int(time.time() * 100000000)
        db.session.add(user)
        db.session.commit()
        return user


class RegisterCompanyForm(FlaskForm):
    """企业注册表单。"""
    email = StringField('邮箱', validators=[DataRequired(message='请填写内容'),
                                          Email(message='请输入合法的Email地址')])
    password = PasswordField('密码', validators=[DataRequired(message='请填写密码'),
                                               Length(6, 24, message='须在6～24个字符之间'),
                                               Regexp(r'^[a-zA-Z]+\w+', message='仅限使用英文、数字、下划线，并以英文开头')])
    repeat_password = PasswordField('重复密码', validators=[DataRequired(message='请填写密码'),
                                                        EqualTo('password', message='两次密码不一致')])
    name = StringField('企业名称', validators=[DataRequired(message='请填写内容'),
                                           Length(2, 32, message='须在2～32个字符之间')])
    # 下拉选择：(值, 显示文字)，这里值和文字相同
    finance_stage = SelectField('融资阶段', choices=[(i, i) for i in FINANCE_STAGE])
    field = SelectField('行业领域', choices=[(i, i) for i in FIELD])
    description = StringField('公司简介', validators=[Length(0, 50, message='最多50个字符')])
    submit = SubmitField('提交')

    def validate_email(self, field):
        """自定义邮箱校验：个人表和企业表里都不能已存在这个邮箱。"""
        if User.query.filter_by(email=field.data).first() or \
                Company.query.filter_by(email=field.data).first():
            raise ValidationError('邮箱已被其他账号使用')

    def create_company(self):
        """校验通过后调用：创建 Company 并写库。"""
        company = Company()
        company.name = self.name.data
        company.email = self.email.data
        company.password = self.password.data
        db.session.add(company)
        db.session.commit()
        return company


class LoginForm(FlaskForm):
    """登录表单（个人和企业共用）。"""
    email = StringField('邮箱', validators=[DataRequired(message='请填写内容'),
                                          Email(message='请输入合法的email地址')])
    password = PasswordField('密码', validators=[DataRequired(message='请填写密码'),
                                               Length(6, 24, message='须在6～24个字符之间')])
    remember_me = BooleanField('记住登录状态')  # 勾选后登录态保持更久
    submit = SubmitField('登录')


class UserDetailForm(RegisterUserForm):
    """个人资料编辑表单：复用注册表单的字段和校验，只覆盖邮箱查重逻辑。"""

    def validate_email(self, field):
        """邮箱可以保持不变，但改成别人的邮箱不行。"""
        if current_user.email != self.email.data and \
                User.query.filter_by(email=field.data).first():
            raise ValidationError('邮箱已被其他账号使用')

    def update_detail(self, user):
        """把表单里的新资料写回当前用户。"""
        user.name = self.name.data
        user.email = self.email.data
        user.password = self.password.data
        db.session.add(user)
        db.session.commit()
        return user


class UserResumeForm(FlaskForm):
    """简历上传表单（只允许图片，大小由 app.config['MAX_CONTENT_LENGTH'] 限制）。"""
    resume = FileField('简历上传（暂仅支持图片，300KB以内）', validators=[
                FileAllowed(uploaded_resume, '不符合文件格式'),  # 扩展名必须属于 IMAGES
                FileRequired('文件未选择')])                    # 必须选了文件
    submit = SubmitField('上传')

    def upload_resume(self, user):
        """保存上传的文件，并把访问 URL 存到用户的 resume 字段。"""
        # uploaded_resume.save 会把文件存到 UPLOADED_RESUME_DEST，用随机文件名避免重名
        filename = uploaded_resume.save(self.resume.data, name=random_name())
        resume_url = uploaded_resume.url(filename)  # 生成访问路径
        user.resume = resume_url
        db.session.add(user)
        db.session.commit()
        return resume_url


class CompanyDetailForm(FlaskForm):
    """企业资料编辑表单。"""
    address = StringField('办公地址', validators=[Length(0, 128, message='最多128个字符')])
    logo = FileField('LOGO 上传（300KB以内）', validators=[
                FileAllowed(uploaded_logo, '不符合图片格式或大小')])
    finance_stage = SelectField('融资阶段', choices=[(i, i) for i in FINANCE_STAGE])
    field = SelectField('行业领域', choices=[(i, i) for i in FIELD])
    website = StringField('企业网址', validators=[URL(message='请输入正确网址')])
    description = TextAreaField('企业简介', validators=[Length(0, 50, message='最多50个字符')])
    details = CKEditorField('企业详情', validators=[Length(0, 1000, message='最多1000个字符')])
    submit = SubmitField('提交')

    def update_detail(self, company):
        """保存企业资料和 LOGO。"""
        # populate_obj：把表单字段值按同名批量赋给 company 对象
        self.populate_obj(company)
        filename = uploaded_logo.save(self.logo.data, name=random_name())
        logo_url = uploaded_logo.url(filename)
        company.logo = logo_url
        db.session.add(company)
        db.session.commit()
        return logo_url


class JobForm(FlaskForm):
    """职位新建/编辑表单（企业用户使用）。"""
    name = StringField('职位名称', validators=[DataRequired(message='请填写内容'), Length(4, 64)])
    salary_min = IntegerField('最低薪水（单位：千元）', validators=[DataRequired(message='请填写整数')])
    salary_max = IntegerField('最高薪水（单位：千元）', validators=[DataRequired(message='请填写整数')])
    city = StringField('工作城市', validators=[DataRequired(message='请填写内容'),
                                           Length(0, 16, message='最多16个字符')])
    tags = StringField('职位标签(用逗号区隔)', validators=[Length(0, 64)])
    exp = SelectField('工作年限', choices=[(i, i) for i in EXP])
    education = SelectField('学历要求', choices=[(i, i) for i in EDUCATION])
    treatment = CKEditorField('职位待遇', validators=[Length(0, 256, message='最多256个字符')])
    description = CKEditorField('职位描述', validators=[DataRequired(message='请填写内容')])
    # coerce=bool 把提交的字符串转成布尔值；选项是 (True, '立即发布') / (False, '暂不发布')
    is_enable = SelectField('发布', choices=[(True, '立即发布'), (False, '暂不发布')], coerce=bool)
    submit = SubmitField('提交')

    def validate_salary_min(self, field):
        """自定义最低薪水校验：0~100 且必须小于最高薪水。"""
        if field.data <= 0 or field.data > 100:
            raise ValidationError('须填写0～100之间的整数')
        if self.salary_max.data and field.data >= self.salary_max.data:
            raise ValidationError('需要小于最高薪水')

    def validate_salary_max(self, field):
        """自定义最高薪水校验：0~100 且必须大于最低薪水。"""
        if field.data <= 0 or field.data > 100:
            raise ValidationError('须填写0~100之间的整数')
        if self.salary_min.data and field.data <= self.salary_min.data:
            raise ValidationError('需要大于最低薪水')

    def create_job(self, company_id):
        """新建职位并写库，company_id 为当前登录企业的 id。"""
        job = Job()
        self.populate_obj(job)  # 批量赋值表单字段到 job
        job.company_id = company_id
        db.session.add(job)
        db.session.commit()
        return job

    def update_job(self, job):
        """把表单修改写回已有职位。"""
        self.populate_obj(job)
        db.session.add(job)
        db.session.commit()
        return job


def random_name():
    """
    生成随机的上传文件名（20 个随机字符 + '.'）。
    原代码意图用随机名防止文件重名/覆盖；返回的是十六进制摘要加后缀，
    实际保存时 Flask-Reuploaded 会再处理扩展名。
    """
    key = ''.join([chr(random.randint(48, 122)) for _ in range(20)])
    h = hmac.new(key.encode('utf-8'), digestmod='MD5')
    return h.hexdigest() + '.'
