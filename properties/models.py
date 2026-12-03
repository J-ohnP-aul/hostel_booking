from django.db import models

# Create your models here.

class Property(models.Model):
  name = models.CharField(max_length=100)
  image = models.ImageField(upload_to='images/')
  description = models.TextField(blank=True)
  
  class Meta:
    ordering = ['name']
    verbose_name = 'Property'
    verbose_name_plural = 'Properties'

  def __str__(self):
      return self.name
    
class Unit(models.Model):
  property = models.ForeignKey(Property, on_delete=models.CASCADE, related_name='units')
  unit_code = models.CharField(max_length=50, unique=True)
  name = models.CharField(max_length=100)
  description = models.TextField(blank=True)
  
  class Meta:
    ordering = ['name']
    verbose_name = 'Unit'
    verbose_name_plural = 'Units'

  def __str__(self):
    return self.name