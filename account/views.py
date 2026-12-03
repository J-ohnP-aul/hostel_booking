from django.shortcuts import redirect, render
from django.contrib.auth import authenticate, login
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils.http import url_has_allowed_host_and_scheme

from .forms import LoginForm, UserRegistrationForm, UserEditForm, ProfileEditForm
from .models import Profile

# Create your views here.

def user_login(request):
  next_url = request.POST.get('next') or request.GET.get('next', '')
  if request.method == 'POST':
    form = LoginForm(request.POST)
    if form.is_valid():
      cd = form.cleaned_data
      user = authenticate(
        request,
        username = cd['username'],
        password = cd['password']
      )
      if user is not None:
        if user.is_active:
          login(request, user)
          if next_url and url_has_allowed_host_and_scheme(
            next_url,
            allowed_hosts={request.get_host()},
            require_https=request.is_secure()
          ):
            return redirect(next_url)
          return redirect('dashboard')
        else:
          form.add_error(None, 'This account is disabled.')
      else:
        form.add_error(None, 'The username or password was not recognized.')
  else:
    form = LoginForm()
  return render(
    request,
    'account/login.html',
    {'form': form, 'next': next_url}
  )


@login_required
def dashboard(request):
  if request.user.is_staff:
    return redirect('property_dashboard')
  Profile.objects.get_or_create(user=request.user)
  return render(
    request, 
    'account/dashboard.html', 
    {'section': 'dashboard'}
  )

def register(request):
  if request.method == 'POST':
    user_form = UserRegistrationForm(request.POST)
    if user_form.is_valid():
      # Create a new user object but avoid saving it yet
      new_user = user_form.save(commit=False)
      # Set the chosen password
      new_user.set_password(user_form.cleaned_data['password'])
      # Save the User object
      new_user.save()
      Profile.objects.create(user=new_user)
      return render(
        request, 
        'account/register_done.html', 
        {'new_user': new_user}
      )
  else:
    user_form = UserRegistrationForm()
  return render(
    request, 
    'account/register.html', 
    {'user_form': user_form}
  )
  
 
@login_required
def edit(request):
  profile, _ = Profile.objects.get_or_create(user=request.user)
  if request.method == 'POST':
    user_form = UserEditForm(instance=request.user, data=request.POST)
    profile_form = ProfileEditForm(
      instance=profile,
      data=request.POST,
      files=request.FILES
    )
    if user_form.is_valid() and profile_form.is_valid():
      user_form.save()
      profile_form.save()
      messages.success(
        request, 
        'Profile updated successfully'
      )
    else:
      messages.error(
        request, 
        'Error updating your profile'
      )
  else:
    user_form = UserEditForm(instance=request.user)
    profile_form = ProfileEditForm(instance=profile)
  return render(
    request, 
    'account/edit.html', 
    {'user_form': user_form, 'profile_form': profile_form}
  )
