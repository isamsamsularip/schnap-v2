<?php

use Illuminate\Http\Request;
use Illuminate\Support\Facades\Route;
use App\Models\Product;
use App\Models\MasterList;
use Illuminate\Support\Facades\Http;
use Symfony\Component\HttpFoundation\StreamedResponse;
use App\Models\User;
use App\Models\Brand;
use App\Models\Order;
use Symfony\Component\Process\Process;
use Illuminate\Support\Facades\Redis;

/*
|--------------------------------------------------------------------------
| API Routes
|--------------------------------------------------------------------------
|
| Here is where you can register API routes for your application. These
| routes are loaded by the RouteServiceProvider and all of them will
| be assigned to the "api" middleware group. Make something great!
|
*/

Route::middleware('auth:sanctum')->get('/user', function (Request $request) {
    return $request->user();
});

Route::post('/login', function (Request $request) {
    $request->validate([
        'email' => 'required|email',
        'password' => 'required'
    ]);

    $user = User::where('email', $request->email)->first();

    if (!$user || !Hash::check($request->password, $user->password)) {
        return response()->json(['message' => 'Invalid credentials'], 401);
    }

    $token = $user->createToken('auth_token')->plainTextToken;

    return response()->json([
        'token' => $token,
        'user' => $user
    ]);
});

Route::middleware(['auth:sanctum', 'throttle:20000,1'])->group(function () {

    Route::prefix('redis-products')->group(function () {
        Route::get('/', function () {
            $page = request()->get('page', 1); // default page=1

            $pattern = "newly:detail:*:*:{$page}:*:*";
            $keys = Redis::keys($pattern);

            $data = [];
            $jsons = ['image_pairs', 'shipping_params', 'main_pair', 'product_features', 'detailed_params'];

            foreach ($keys as $key) {
                $value = Redis::get($key);
                $item = json_decode($value, true);

                foreach ($jsons as $json) {
                    if (isset($item[$json]) && is_string($item[$json])) {
                        $item[$json] = json_decode($item[$json], true);
                    }
                }

                $data[] = $item;
            }

            return response()->json([
                'page' => (int) $page,
                'count' => count($data),
                'data' => $data,
            ]);
        });
    });

    Route::prefix('products')->group(function () {
        Route::get('/', function () {

            $model = Product::select()
                ->leftJoin('master_list', "newly.product_code", '=', 'master_list.product_code')
                ->where('master_list.list_price', '>', 0)
                ->when(request()->has('q'), function ($query) {
                    return $query->where(function ($q) {
                        $q->where('product_id', 'like', '%' . request('q') . '%')
                        ->orWhere("newly.product_code", 'like', '%' . request('q') . '%')
                        ->orWhere("newly.brand_name", 'like', '%' . request('q') . '%')
                        ->orWhere('product', 'like', '%' . request('q') . '%');
                    });
                })
                ->when(request()->has('status'), function ($query) {
                    return $query->where('status', 'like', request('status'));
                })
                ->paginate(request()->query('per_page', 30));

            if ($model->isEmpty()) {
                return response()->json(['message' => 'No data found'], 404);
            }

            return response()->json(
                $model
            );
        });
    });

    Route::get('/suppliers', function () {
        $suppliers = MasterList::select('suplier_id as id', 'suplier as name')
            ->distinct()
            ->where('suplier', '!=', '')
            ->where('suplier_id', '!=', 0)
            ->orderBy('suplier')
            ->get();

        if ($suppliers->isEmpty()) {
            return response()->json(['message' => 'No suppliers found'], 404);
        }

        return response()->json($suppliers);
    });

    Route::get('/brands', function () {
        $brands = Brand::select('variant_id as id', 'variant as name', 'image_pair', 'seo_name')
            ->get();

        if ($brands->isEmpty()) {
            return response()->json(['message' => 'No brands found'], 404);
        }

        return response()->json($brands);
    });

    Route::get('/stats', function () {
        $liveSuppliers = Product::select('suplier_id as id', \DB::raw('COUNT(*) as total_products'))
            ->where('suplier_id', '!=', 0)
            ->groupBy('suplier_id')
            ->get();

        $suppliers = MasterList::select('suplier_id as id', \DB::raw('COUNT(*) as total_products'))
            ->where('suplier_id', '!=', 0)
            ->groupBy('suplier_id')
            ->get();


        $liveBrands = Product::select('brand_id as id', \DB::raw('COUNT(*) as total_products'))
            ->where('brand_id', '!=', 0)
            ->groupBy('brand_id')
            ->get();

        $brands = MasterList::select('brand_id as id', \DB::raw('COUNT(*) as total_products'))
            ->where('brand_id', '!=', 0)
            ->groupBy('brand_id')
            ->get();

        return response()->json([$liveSuppliers, $suppliers, $liveBrands, $brands]);
    });

    Route::get('/orders/stats', function () {
        $orders = Order::select(
            DB::raw('DATE_FORMAT(FROM_UNIXTIME(timestamp), "%Y-%m") AS month'),
            DB::raw('sum(total) as revenue'),
            DB::raw('sum(subtotal) as total'),
            DB::raw('sum(shipping_cost) as shipping_cost'),
            DB::raw('sum(subtotal_discount) as discount'),
            DB::raw('sum(subtotal * 0.30) as net_estimation')
        )
        ->whereIn('status', ['C', 'P'])
        ->where('is_parent_order', 'N')
        ->groupBy('month')
        ->orderBy('month', 'desc')
        ->get();

        if ($orders->isEmpty()) {
            return response()->json(['message' => 'No orders found'], 404);
        }

        return response()->json($orders);
    });

    Route::get('/orders', function () {
        $orders = Order::select('order_id', 'subtotal', 'total', 'products')
                ->paginate(request()->query('per_page', 30));

        if ($orders->isEmpty()) {
            return response()->json(['message' => 'No orders found'], 404);
        }

        return response()->json($orders);
    });
});

Route::get('/kill/{pid}', function (Request $request) {
    $pid = request('pid');

    if (!$pid || !is_numeric($pid)) {
        return response()->json(['error' => 'Invalid PID'], 400);
    }

    @exec("kill -9 " . escapeshellarg($pid), $output, $status);
    if ($status === 0) {
        return response()->json(['message' => "Process $pid killed successfully via exec()"]);
    } else {
        return response()->json(['error' => "Failed to kill process $pid"], 500);
    }
});

Route::get('/py', function (Request $request) {
    return response()->stream(function () {
        echo "event: start\ndata: [START]\n\n";
        ob_flush(); flush();

        // Build command
        $cmd = [
            '/opt/homebrew/var/www/schnap-v2/py/myenv/bin/python',
            '/opt/homebrew/var/www/schnap-v2/py/'.(request('type')).'.py',
        ];

        if(request('suplier_id')) {
            $cmd[] = '--FILTER-SUPLIER-ID';
            $cmd[] = request('suplier_id');
        }

        if(request('brand_id')) {
            $cmd[] = '--FILTER-BRAND-ID';
            $cmd[] = request('brand_id');
        }

        if(request('type') == 'pull') {
            $cmd = array_merge($cmd, [
                '--ITEMS-PER-PAGE', '500',
                #'--TOTAL-PAGES', '1',
            ]);
        }

        if(request('type') == 'push') {
            $cmd = array_merge($cmd, [
                '--LIMIT', '300000',
            ]);
        }

        $descriptors = [
            1 => ['pipe', 'w'], // stdout
            2 => ['pipe', 'w'], // stderr
        ];

        $process = proc_open($cmd, $descriptors, $pipes);

        if (is_resource($process)) {
            echo "event: cmd\ndata: ".implode(' ', $cmd)."\n\n";
            ob_flush(); flush();

            // Get PID
            $status = proc_get_status($process);
            $pid = $status['pid'] ?? null;

            if ($pid) {
                echo "event: pid\ndata: $pid\n\n";
                ob_flush(); flush();
            }

            // Read stdout and stderr
            foreach ($pipes as $pipe) {
                stream_set_blocking($pipe, false);
            }

            while (true) {
                $read = [$pipes[1], $pipes[2]];
                $write = $except = null;
                if (stream_select($read, $write, $except, 0, 200000)) {
                    foreach ($read as $r) {
                        $line = fgets($r);
                        if ($line !== false) {
                            $line = trim($line);
                            echo "data: $line\n\n";
                            ob_flush(); flush();
                        }
                    }
                }

                $status = proc_get_status($process);
                if (!$status['running']) break;
            }

            // Close pipes
            foreach ($pipes as $pipe) {
                fclose($pipe);
            }

            proc_close($process);
        }

        echo "event: done\ndata: [DONE]\n\n";
        ob_flush(); flush();
    }, 200, [
        'Content-Type' => 'text/event-stream',
        'Cache-Control' => 'no-cache',
        'Connection' => 'keep-alive',
    ]);
});
