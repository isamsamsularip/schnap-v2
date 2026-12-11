<?php

use Illuminate\Support\Facades\Route;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Auth;
use Illuminate\Support\Facades\DB;

/*
|--------------------------------------------------------------------------
| Web Routes
|--------------------------------------------------------------------------
|
| Here is where you can register web routes for your application. These
| routes are loaded by the RouteServiceProvider and all of them will
| be assigned to the "web" middleware group. Make something great!
|
*/


Route::get('/', function () {
    return view('auth');
});

Route::get('/login', function () {
    return view('auth');
})->name('login');

Route::post('/login', function (Request $request) {
    $credentials = $request->validate([
        'email' => 'required|email',
        'password' => 'required'
    ]);

    if (Auth::attempt($credentials)) {
        $request->session()->regenerate();
        session(['token' => Auth::user()->createToken('authToken')->plainTextToken]);
        return redirect()->intended('/supliers');
    }

    return back()->withErrors([
        'email' => 'Wrong email or password.'
    ]);
});

Route::get('/configs', function () {
    $configs = DB::table('configs')->pluck('value', 'name'); // Fetch key-value pairs
    return view('configs', compact('configs'));
})->name('configs');

Route::put('/configs/update', function (Request $request) {
    foreach ($request->configs as $key => $value) {
        DB::table('configs')->where('name', $key)->update(['value' => $value]);
    }

    return redirect()->route('configs')->with('success', 'Configuration updated successfully!');
})->name('configs.update');

Route::get('/products', function () {
    return view('products');
})->name('products');

Route::get('/orders', function () {
    return view('orders');
})->name('orders');

Route::get('/supliers', function () {
    return view('supliers');
})->name('supliers');

Route::post('/logout', function (Request $request) {
    Auth::logout();
    $request->session()->invalidate();
    $request->session()->regenerateToken();
    return redirect('/login');
})->name('logout');
