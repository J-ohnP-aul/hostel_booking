from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password

from .models import Profile


class StyledFormMixin:
  def __init__(self, *args, **kwargs):
    super().__init__(*args, **kwargs)
    for field in self.fields.values():
      if isinstance(field.widget, forms.FileInput):
        css_class = 'file-input w-full'
      elif isinstance(field.widget, forms.Textarea):
        css_class = 'textarea w-full'
      elif isinstance(field.widget, forms.Select):
        css_class = 'select w-full'
      elif isinstance(field.widget, forms.CheckboxInput):
        css_class = 'checkbox'
      else:
        css_class = 'input w-full'
      field.widget.attrs['class'] = css_class


class LoginForm(StyledFormMixin, forms.Form):
  username = forms.CharField()
  password = forms.CharField(
    widget=forms.PasswordInput(attrs={'autocomplete': 'current-password'})
  )
  
class UserRegistrationForm(StyledFormMixin, forms.ModelForm):
  password = forms.CharField(
    label='Password',
    widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'})
  )
  password2 = forms.CharField(
    label='Repeat password',
    widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'})
  )

  class Meta:
    model = get_user_model()
    fields = ('username', 'email')

  def clean_password2(self):
    cd = self.cleaned_data
    password = cd.get('password')
    password2 = cd.get('password2')
    if not password or not password2:
      return password2
    if password != password2:
      raise forms.ValidationError('Passwords don\'t match.')
    try:
      validate_password(password, self.instance)
    except forms.ValidationError as error:
      self.add_error('password', error)
    return password2
  
  def clean_email(self):
    data = self.cleaned_data["email"]
    if get_user_model().objects.filter(email=data).exists():
      raise forms.ValidationError("Email already exists.")
    return data
  
class UserEditForm(StyledFormMixin, forms.ModelForm):
  class Meta:
    model = get_user_model()
    fields = ('first_name', 'last_name', 'email')
  def clean_email(self):
    data = self.cleaned_data['email']
    qs = get_user_model().objects.exclude(pk=self.instance.pk).filter(email=data)
    if qs.exists():
      raise forms.ValidationError("Email already exists.")
    return data


class ProfileEditForm(StyledFormMixin, forms.ModelForm):
  class Meta:
    model = Profile
    fields = ('date_of_birth', 'photo')