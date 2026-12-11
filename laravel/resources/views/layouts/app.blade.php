<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1, user-scalable=no" />
    <meta name="theme-color" content="#fff" />
    <meta name="android:theme-color" content="#fff" />
    <meta name="theme-color" media="(prefers-color-scheme: light)" content="#fff" />
    <meta name="theme-color" media="(prefers-color-scheme: dark)" content="#fff" />
    <meta name="description" content="Schnap Agent">

    <title>Schnap Agent</title>
    <link rel="stylesheet" href="assets/bootstrap/bootstrap.min.css" />
    <link rel="stylesheet" href="assets/style.css?v=1.1" />
    <link rel="stylesheet" href="assets/icon/bootstrap-icons.min.css">
    <link rel="manifest" href="assets/fav/site.webmanifest">

    <link rel="apple-touch-icon" sizes="180x180" href="assets/fav/apple-touch-icon.png">
    <link rel="icon" type="image/png" sizes="32x32" href="assets/fav/favicon-32x32.png">
    <link rel="icon" type="image/png" sizes="16x16" href="assets/fav/favicon-16x16.png">
    @yield('style')
</head>

<body class="d-flex">

    <!-- Sidebar -->
    <nav class="active">
        <div>
            <img src="assets/logo.jpeg" @click="navIsActive = !navIsActive">
        </div>
        <ul class="nav nav-pills flex-column mb-auto">
            <li class="nav-item">
                <a href="{{ route('products') }}" class="nav-link">Products</a>
            </li>
            <li class="nav-item">
                <a href="{{ route('supliers') }}" class="nav-link">Suppliers</a>
            </li>
            <li class="nav-item">
                <a href="{{ route('orders') }}" class="nav-link">Orders</a>
            </li>
            <li>
                <form action="{{ route('logout') }}" method="POST">
                    @csrf
                    <button type="submit" style="background:none;margin: 0; border: none;" class="nav-link w-100">Logout</button>
                </form>
            </li>
        </ul>
    </nav>

    <!-- Content -->
    <main class="w-100">
        <div class="no-container">
            @yield('content')
        </div>
    </main>

    <script type="text/javascript">
        const nav = document.querySelector('nav');
        const logo = document.querySelector('nav > div');

        logo.addEventListener('click', () => {
            nav.classList.toggle('active');
        });
    </script>

    @yield('bottom')
</body>
</html>
