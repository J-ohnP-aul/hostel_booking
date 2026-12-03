from django import forms

from .models import Property, Unit


class PropertyForm(forms.ModelForm):
    class Meta:
        model = Property
        fields = ['name', 'image', 'description']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'input input-bordered w-full'}),
            'image': forms.ClearableFileInput(attrs={'class': 'file-input file-input-bordered w-full'}),
            'description': forms.Textarea(attrs={'class': 'textarea textarea-bordered w-full', 'rows': 4}),
        }


class UnitForm(forms.ModelForm):
    class Meta:
        model = Unit
        fields = ['appartment', 'unit_code', 'description', 'monthly_rent']
        labels = {'appartment': 'Property', 'monthly_rent': 'Monthly rent (KES)'}
        widgets = {
            'appartment': forms.Select(attrs={'class': 'select select-bordered w-full'}),
            'unit_code': forms.TextInput(attrs={'class': 'input input-bordered w-full'}),
            'description': forms.Textarea(attrs={'class': 'textarea textarea-bordered w-full', 'rows': 4}),
            'monthly_rent': forms.NumberInput(attrs={'class': 'input input-bordered w-full', 'min': '1', 'step': '1'}),
        }
