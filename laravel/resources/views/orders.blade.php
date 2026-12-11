@extends('layouts.app')

@section('title', 'Orders')

@section('style')
    <style type="text/css">
        [v-cloak] {
          display: none;
        }
        .smaller {
            font-size: 10px !important;
        }
        table td, th {
            white-space: nowrap;
            font-variant-numeric: tabular-nums;
            padding: 4px 16px !important;
        }
        th {
            text-align: center;
        }
    </style>
@endsection

@section('content')
    <div id="app" v-cloak>
        <div class="main-title">
            <h1>Orders</h1>
        </div>
        <div class="p-4 scroll-box">
            <div class="d-flex">
                <div class="flex-grow-1">
                    <label class="form-label">Filter</label>
                    <div>
                        <div class="input-group" role="group">
                            <input autocomplete="off" type="text" class="smaller form-control shadow-none border-secondary" placeholder="Search" v-model="q.orders">
                            <button type="button" :class="{'smaller ps-3 pe-3 btn btn-outline-secondary': 1, 'active': filter.status=='A'}" @click="filter.status='A';pages.orders.currentPage=1;changeOrdersPage(1)">A</button>
                            <button type="button" :class="{'smaller ps-3 pe-3 btn btn-outline-secondary': 1, 'active': filter.status=='X'}" @click="filter.status='X';pages.orders.currentPage=1;changeOrdersPage(1)">X</button>
                            <button type="button" :class="{'smaller ps-3 pe-3 btn btn-outline-secondary': 1, 'active': filter.status=='R'}" @click="filter.status='R';pages.orders.currentPage=1;changeOrdersPage(1)">R</button>
                            <button type="button" :class="{'smaller ps-3 pe-3 btn btn-outline-secondary': 1, 'active': filter.status=='D'}" @click="filter.status='D';pages.orders.currentPage=1;changeOrdersPage(1)">D</button>
                            <button type="button" :class="{'smaller ps-3 pe-3 btn btn-outline-secondary': 1, 'active': filter.status=='H'}" @click="filter.status='H';pages.orders.currentPage=1;changeOrdersPage(1)">H</button>
                            <button type="button" :class="{'smaller ps-3 pe-3 btn btn-outline-secondary': 1, 'active': filter.status=='%'}" @click="filter.status='%';pages.orders.currentPage=1;changeOrdersPage(1)">All</button>
                        </div>
                    </div>
                </div>
            </div>
        	<div>
                <div v-if="orders.length">
                    <table class="table-order table small mb-3 mt-4 smaller">
                        <tbody>
                            <tr>
                                <th>Month</th>
                                <th>Revenue</th>
                                <!-- <th>Discount</th>
                                <th>Shipping</th> -->
                                <th>Good Sales</th>
                                <th>Gross Est (30%)</th>
                                <th>Growth</th>
                                <th>Target</th>
                                <th>Note</th>
                            </tr>
                        </thead>
                        <tbody>
                            <tr v-for="(order, index) in orders" v-if="index < orders.length-1">
                                <td><< order.month >></td>
                                <td class="text-end"><< numberFormat(order?.revenue) >></td>
                                <!-- <td class="text-end"><< numberFormat(order?.discount) >></td>
                                <td class="text-end"><< numberFormat(order?.shipping_cost) >></td> -->
                                <td class="text-end"><< numberFormat(order?.total) >></td>
                                <td class="text-end"><< numberFormat(order?.net_estimation) >></td>
                                <td class="text-end">
                                    << (((order.net_estimation - orders[index+1]?.net_estimation) / orders[index+1]?.net_estimation) * 100).toFixed(0) >>%
                                </td>
                                <td class="text-end">
                                    << (order?.total / 2500).toFixed(0)  >>%
                                </td>
                                <td width="100%"></td>
                            </tr>
                        </tbody>
                    </table>
                </div>

                <div v-if="!orders.length" class="mt-4">
                    <div class="alert alert-warning">No order found...</div>
                </div>
    		</div>
        </div>

    </div>
@endsection

@section('bottom')
    <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/js/bootstrap.bundle.min.js"></script>
    <script src="https://cdn.jsdelivr.net/npm/vue@2.7.16/dist/vue.min.js"></script>
    <script src="https://cdn.jsdelivr.net/npm/axios/dist/axios.min.js"></script>
    
    <!-- <script src="/assets/bootstrap/bootstrap.bundle.min.js"></script>
    <script src="/assets/vue-prod.min.js"></script>
    <script src="/assets/axios.min.js"></script> -->

    <script>
    new Vue({
        el: "#app",
        delimiters: ["<<", ">>"],
        data: {
            orders: [],
            pages: {
                orders: {
                    currentPage:{{ request('page') ?? 1 }},
                    lastPage:null,
                    perPage:null,
                    total:null,
                    from:null,
                    to:null
                },
            },
            filter: {
                status: "{{ request('status') ?? '%' }}",
            },
            q: {
                orders:  "{{ request('q') ?? '' }}",
            }
        },
        watch: {
            "q.orders"() {
                clearTimeout(this.searchTimeout);
                this.searchTimeout = setTimeout(() => {
                    this.pages.orders.currentPage = 1
                    this.changeOrdersPage(1);
                }, 200);
            },
        },
        mounted() {
			this.getOrders();
        },
        methods: {
            handleError(error) {
                if (error.response && error.response.status === 401) {
                    window.location.href = "./login";
                }
            },
            getOrders() {
                const filter = new URLSearchParams(this.filter).toString();
                const page = this.pages.orders.currentPage
                const qs = "?page="+page+"&"+filter+"&"+"q="+this.q.orders

                history.pushState({}, '', qs);

                axios.get("./api/orders/stats"+qs, {
                    headers: { 'Authorization': `Bearer {{ session('token') }}` }
                })
                .then((resp) => {
                    this.orders = resp.data;
                })
                .catch((error) => {
                    console.error(error);
                    this.orders = [];
                    this.handleError(error);
                });
            },
            numberFormat(number) {
                return number.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
            }
        }
    });
    </script>
@endsection
