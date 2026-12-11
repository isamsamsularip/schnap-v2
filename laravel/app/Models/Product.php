<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Factories\HasFactory;
use Illuminate\Database\Eloquent\Model;

class Product extends Model
{
    use HasFactory;
    protected $table = "newly";
    protected $fillable = [];
    protected $casts = [
        'image_pairs' => 'array',
        'shipping_params' => 'array',
        'main_pair' => 'array',
        'product_features' => 'array',
        'detailed_params' => 'array',
    ];
}
