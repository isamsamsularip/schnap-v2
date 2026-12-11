@extends('layouts.app')

@section('title', 'Products')

@section('style')
    <style type="text/css">
        .toast {
            width: auto;
        }
        .table-product > tbody > tr:nth-child(1) > td {
            padding-top: 0px !important;
        }
        .table-product > tbody > tr > td {
            padding-top: 16px !important;
            padding-bottom: 16px !important;
        }
        .table-product img {
            width: 25px;
            height: 25px;
            border: 1px solid #ddd;
            margin: 2px;
            padding: 2px;
            object-fit: contain;
        }
        .table-detail {
            width: 100%;
            margin-top: 8px;
        }
        .table-detail label {
            font-weight: bold;
            font-size: 8px !important;
            text-transform: uppercase;
        }
        .table-detail td {
            border: 1px solid #ddd;
            padding: 8px;
            vertical-align: top;
        }
        .table-detail ul {
            padding: 0;
            padding-left: 16px;
            padding-right: 8px;
            margin: 0;
        }
        .table-detail li {
            margin-bottom: 3px;
        }

        [v-cloak] {
          display: none;
        }
        .smaller {
            font-size: 10px !important;
        }
    </style>
@endsection

@section('content')
    <div id="app" v-cloak>
        <div class="main-title">
            <h1>Products</h1>
        </div>
        <div class="p-4 scroll-box">
            <div class="d-flex">
                <div class="flex-grow-1">
                    <label class="form-label">Filter</label>
                    <div>
                        <div class="input-group" role="group">
                            <input autocomplete="off" type="text" class="smaller form-control shadow-none border-secondary" placeholder="Search" v-model="q.products">
                            <button type="button" :class="{'smaller ps-3 pe-3 btn btn-outline-secondary': 1, 'active': filter.status=='A'}" @click="filter.status='A';pages.products.currentPage=1;changeProductsPage(1)">A</button>
                            <button type="button" :class="{'smaller ps-3 pe-3 btn btn-outline-secondary': 1, 'active': filter.status=='X'}" @click="filter.status='X';pages.products.currentPage=1;changeProductsPage(1)">X</button>
                            <button type="button" :class="{'smaller ps-3 pe-3 btn btn-outline-secondary': 1, 'active': filter.status=='R'}" @click="filter.status='R';pages.products.currentPage=1;changeProductsPage(1)">R</button>
                            <button type="button" :class="{'smaller ps-3 pe-3 btn btn-outline-secondary': 1, 'active': filter.status=='D'}" @click="filter.status='D';pages.products.currentPage=1;changeProductsPage(1)">D</button>
                            <button type="button" :class="{'smaller ps-3 pe-3 btn btn-outline-secondary': 1, 'active': filter.status=='H'}" @click="filter.status='H';pages.products.currentPage=1;changeProductsPage(1)">H</button>
                            <button type="button" :class="{'smaller ps-3 pe-3 btn btn-outline-secondary': 1, 'active': filter.status=='%'}" @click="filter.status='%';pages.products.currentPage=1;changeProductsPage(1)">All</button>
                        </div>
                    </div>
                </div>
            </div>
        	<div>
                <div v-if="products.length">
                    <table class="table-product table w-100 small mb-3 mt-4">
                        <tbody>
                            <tr v-for="(product, index) in products">
                                <td width="1" class="fw-bold">
                                    << ( (pages.products.currentPage - 1) * pages.products.perPage + index + 1 ) >>
                                </td>
                                <td>
                                    <div class="fw-bold"><< product.product >></div>
                                    <div>#<a :href="'//schnap.com.au/sepadmin.php?dispatch=products.update&product_id='+product.product_id" target="blank"><< product.product_id >></a> &middot << product.product_code >> &middot << product.brand_name >></div>
                                    <div class="d-flex">
                                        <div>
                                            <table class="table-detail smaller">
                                                <tbody>
                                                    <tr>
                                                        <td style="white-space: nowrap;">
                                                            <ul>
                                                                <li>
                                                                    <label>Category</label>
                                                                    <div><< product.category_names >></div>
                                                                </li>
                                                                <li>
                                                                    <label>Dimension</label>
                                                                    <div><< product.box_length >>x<< product.box_width >>x<< product.box_height >> &middot; << product.weight >>KG</div>
                                                                </li>
                                                                <li>
                                                                    <label>Unit Name</label>
                                                                    <div><< product.units_in_product >> << product.unit_name >></div>
                                                                </li>
                                                                <li>
                                                                    <label>Stock</label>
                                                                    <div><< product.amount >></div>
                                                                </li>
                                                            </ul>
                                                        </td>
                                                        <td>
                                                            <ul>
                                                                <li>
                                                                    <label>T1</label>
                                                                    <div><< product.list_price >></div>
                                                                </li>
                                                                <li>
                                                                    <label>T2</label>
                                                                    <div><< product.price >></div>
                                                                </li>
                                                                <li>
                                                                    <label>T3</label>
                                                                    <div>UNSYNCH</div>
                                                                </li>
                                                            </ul>
                                                        </td>
                                                        <td>
                                                            <ul>
                                                                <li>
                                                                    <label>Meta Url</label>
                                                                    <div>
                                                                        <a :href="'//schnap.com.au/'+product.seo_name+'.html'" target="blank"><< product.seo_name >></a>
                                                                    </div>
                                                                </li>
                                                                <li>
                                                                    <label>Meta Title</label>
                                                                    <div>
                                                                        << product.page_title >>
                                                                    </div>
                                                                </li>
                                                                <li>
                                                                    <label>Meta Description</label>
                                                                    <div>
                                                                        << product.meta_description >>
                                                                    </div>
                                                                </li>
                                                            </ul>
                                                        </td>
                                                        <td rowspan="3" width="25%">
                                                            <ul>
                                                                <li>
                                                                    <label>Images</label>
                                                                    <div>
                                                                        <img :src="product.main_pair.detailed?.image_path" loading="lazy">
                                                                        <img v-for="image in product.image_pairs" :src="image.detailed.image_path" :data-id="image.pair_id" loading="lazy">
                                                                    </div>
                                                                </li>
                                                                <li>
                                                                    <label>Attachment</label>
                                                                    <div>-</div>
                                                                </li>
                                                            </ul>
                                                        </td>
                                                    </tr>
                                                    <tr>
                                                        <td colspan="3">
                                                            <ul>
                                                                <li>
                                                                    <label>Short Description</label>
                                                                    <div><< product.short_description >></div>
                                                                </li>
                                                            </ul>
                                                        </td>
                                                    </tr>
                                                    <tr>
                                                        <td colspan="4">
                                                            <ul>
                                                                <li>
                                                                    <label>Full Description</label>
                                                                    <div style="display:flex">
                                                                        <div>
                                                                            <div>Technical Specifications: <span class="tech">UNSYNCH</span></div>
                                                                            <div>Key Features: <span class="feature">UNSYNCH</span></div>
                                                                            <div>Applications: <span class="apps">UNSYNCH</span></div>
                                                                        </div>
                                                                        <div class="ps-5">
                                                                            <div>Standards &amp; Compliance: <span class="snc">UNSYNCH</span></div>
                                                                            <div>Environmental Benefits: <span class="env">UNSYNCH</span></div>
                                                                            <div>Warranty Information: <span class="warranty">UNSYNCH</span></div>
                                                                        </div>
                                                                        <div class="ps-5">
                                                                            <div>Available Now: <span class="available">UNSYNCH</span></div>
                                                                        </div>
                                                                    </div>
                                                                </li>
                                                            </ul>
                                                        </td>
                                                    </tr>
                                                    <tr>
                                                        <td class="completion">
                                                            <div>Completeness</div>
                                                            <span class="completion-wrap">
                                                                <span class="completeness">21</span>/<span class="expected">24</span> (<span class="percentage">87</span>%)
                                                            </span>
                                                        </td>
                                                        <td colspan="4">
                                                            <ul>
                                                                <li>
                                                                    <label>Premoderation</label>
                                                                    <div><< product.premoderation_reason >></div>
                                                                </li>
                                                            </ul>
                                                        </td>
                                                    </tr>
                                                </tbody>
                                            </table>
                                        </div>
                                    </div>
                                </td>
                                <td><< product.status >></td>
                            </tr>
                        </tbody>
                    </table>

                    <div class="d-flex justify-content-end mt-3 align-items-center small">
                        <span>Items: << pages.products.from >> - << pages.products.to >> of << pages.products.total >>. Page << pages.products.currentPage >> of << pages.products.lastPage >> </span>
                        <button class="btn btn-primary me-2 ms-2" @click="changeProductsPage(pages.products.currentPage - 1)" :disabled="pages.products.currentPage === 1"><i class="bi bi-arrow-left"></i> </button>
                        <button class="btn btn-primary" @click="changeProductsPage(pages.products.currentPage + 1)" :disabled="pages.products.currentPage === pages.products.lastPage"><i class="bi bi-arrow-right"></i> </button>
                    </div>
                </div>

                <div v-if="!products.length" class="mt-4">
                    <div class="alert alert-warning">No product found...</div>
                </div>
    		</div>
            <div class="toast-container position-fixed bottom-0 end-0 p-3">
                <div id="liveToast" :class="'toast align-items-center border-0 '+toast.bg" role="alert" aria-live="assertive" aria-atomic="true" data-bs-delay="1000">
                    <div class="d-flex">
                        <div class="toast-body">
                            << toast.text >>
                        </div>
                    </div>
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
            toast: {
                element:null,
                text: "",
                bg: "text-bg-primary"
            },
            products: [],
            pages: {
                products: {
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
                products:  "{{ request('q') ?? '' }}",
            }
        },
        watch: {
            "q.products"() {
                clearTimeout(this.searchTimeout);
                this.searchTimeout = setTimeout(() => {
                    this.pages.products.currentPage = 1
                    this.changeProductsPage(1);
                }, 200);
            },
        },
        mounted() {
            this.toast.element = bootstrap.Toast.getOrCreateInstance(document.getElementById('liveToast'))
			this.changeProductsPage(this.pages.products.currentPage);
        },
        methods: {
            handleError(error) {
                if (error.response && error.response.status === 401) {
                    window.location.href = "./login";
                }
            },
            getProducts() {
                const filter = new URLSearchParams(this.filter).toString();
                const page = this.pages.products.currentPage
                const qs = "?page="+page+"&"+filter+"&"+"q="+this.q.products

                history.pushState({}, '', qs);

                axios.get("./api/products"+qs, {
                    headers: { 'Authorization': `Bearer {{ session('token') }}` }
                })
                .then((resp) => {
                    this.products = resp.data.data;
                    this.pages.products.total = resp.data.total;
                    this.pages.products.from = resp.data.from;
                    this.pages.products.to = resp.data.to;
                    this.pages.products.currentPage = resp.data.current_page;
                    this.pages.products.lastPage = resp.data.last_page;
                    this.pages.products.perPage = resp.data.per_page;
                })
                .catch((error) => {
                    console.error(error);
                    this.products = [];
                    this.handleError(error);
                });
            },
            changeProductsPage(page) {
                window.scrollTo({ top: 0, left: 0, behavior: "auto" });
                this.pages.products.currentPage = page;
                this.getProducts();
            }
        }
    });
    </script>
@endsection
