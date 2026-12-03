import re

from django import forms


class PhoneNumberForm(forms.Form):
    phone_number = forms.CharField(
        label='M-Pesa phone number',
        max_length=20,
        widget=forms.TextInput(attrs={
            'class': 'input input-bordered w-full',
            'type': 'tel',
            'autocomplete': 'tel',
            'placeholder': '07XX XXX XXX',
            'inputmode': 'tel',
        }),
        help_text='Enter the Safaricom number that should receive the payment prompt.',
    )

    def clean_phone_number(self):
        value = re.sub(r'[^0-9+]', '', self.cleaned_data['phone_number']).lstrip('+')
        if value.startswith('0'):
            value = f'254{value[1:]}'
        elif value.startswith(('7', '1')):
            value = f'254{value}'
        if len(value) != 12 or not value.startswith(('2547', '2541')):
            raise forms.ValidationError('Enter a valid Kenyan Safaricom number, such as 0712 345 678.')
        return value
