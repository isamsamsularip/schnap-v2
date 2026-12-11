@extends('layouts.app')

@section('title', 'Suppliers')

@section('style')
<style>
    [v-cloak] { display: none; }
    a.icon {
        display: inline-block;
        cursor: pointer;
        border-radius: 50px;
        padding: 5px;
        text-align: center;
        opacity: 0.5;
        font-size: 12px;
        text-align: center;
        border: 1px solid #ddd;
        min-width: 20px;
        transform: scale(0.9);
    }
    a.icon > i {
        display: block;
    }
    a.icon:hover {
        opacity: 1;
        transform: scale(1);
    }
    a.icon:hover > i {
        transform: scale(0.7);
    }
    a.icon-pull { color: #007bff; }
    a.icon-push { color: #28a745; }
    a.icon-kill { color: #dc3545; }
    a.icon-symlink { color: blue; }
    .smaller {
        font-size: 10px !important;
    }
    .card * {
        transition: all 0.3s ease-in-out;
    }
    .card {
        margin-top: 30px;
        padding-top: 20px;
        display: block;
        z-index: 1;
        transition: all 0.3s ease;
        box-shadow: 0px 0px 0px rgba(0, 200, 250, 0);
    }
    .card-body .logo {
        position: absolute;
        left: calc(50% - 30px);
        top: -30px;
        background: white;
        border-radius: 60px;
        display: flex;
        width: 60px;
        height: 60px;
        border: 1px solid #ddd;
        overflow: hidden;
        padding: 3px;

    }
    .card-body .logo img {
        width: 100%;
        height: 100%;
        object-fit: contain;
    }

    .card:hover {
        box-shadow: 0px 10px 16px rgba(150, 150, 150, 0.3);
        z-index: 0;
        transform: translateY(-2px);
    }
    .card:hover .logo {
        transform: translateY(-6px) scale(1.05);
    }

    hr {
        border-color: white;
        padding: 1px;
        margin: 8px;
    }
    .content-left {
        flex: 1;
    }
    .content-right {
        flex: 0 0 200px;
        background: #111;
        overflow: hidden;
        transition: all 0.3s ease-in-out;
    }
    .content-right.active {
        flex: 0 0 60%;
    }
    .content-right .progress {
        border-radius: 0;
        background: #111;
        height: 50px;
        position: relative;
    }
    .content-right .progress span,
    .content-right .progress i {
        display: block;
        position: absolute;
        text-align: center;
        width: calc(100% - 120px);
        color: #fff;
        top: 0;
        left: 0;
        line-height: 50px;
        transition: all 0.3s ease-in-out;
    }
    .content-right .progress i.full {
        font-size: 20px;
        cursor: pointer;
        width: 60px;
        right: 0px;
        left: unset;
    }
    .content-right .progress i.stop {
        font-size: 20px;
        cursor: pointer;
        width: 60px;
        right: 60px;
        left: unset;
    }
    .content-right .progress i:hover {
        background: rgba(255,255,255,0.1);
    }
    .content-right .log {
        font-family: monospace;
        color: #00ff99;
        padding: 0px 12px;
        white-space: pre-wrap;
        text-overflow: ellipsis;
        font-size: 8px;
    }
    .content-right.active .log {
        font-size: 14px;
    }
    .border-green {
        border-color: #1B8655;
    }
    .card .btn-group a{
        font-size: 10px;
        padding: 2px;
    }
</style>
@endsection

@section('content')
<div id="app" v-cloak>
    <div class="d-flex overflow-hidden">
        <div class="content-left">
            <div class="main-title">
                <h1>
                    Brands & Suppliers
                </h1>
            </div>
            <div class="p-4 scroll-box">
                <div class="mb-4 d-flex">
                    <div class="flex-grow-1">
                        <label class="form-label">Filter</label>
                        <div>
                            <div class="input-group">
                                <input type="text" class="smaller form-control shadow-none border-secondary" placeholder="Search..." v-model="q" @input="filterData">
                                <button type="button" :class="{'smaller ps-3 pe-3 btn btn-outline-secondary': 1, 'active': filter.status=='B'}" @click="filter.status='B';filterData()">Brands</button>
                                <button type="button" :class="{'smaller ps-3 pe-3 btn btn-outline-secondary': 1, 'active': filter.status=='S'}" @click="filter.status='S';filterData()">Suppliers</button>
                                <button type="button" :class="{'smaller ps-3 pe-3 btn btn-outline-secondary': 1, 'active': filter.status=='%'}" @click="filter.status='%';filterData()">All</button>
                            </div>
                        </div>
                    </div>
                    <div class="ms-3">
                        <label class="form-label">Synch</label>
                        <div>
                            <div class="btn-group">
                                <a class="btn btn-outline-secondary smaller" @click="startPy(command.type, command)" v-for="command in commands">
                                    << command.name >>
                                </a>
                            </div>
                        </div>
                    </div>
                </div>

                <div class="row g-3">

                    <!-- supplier -->
                    <div class="col-md-6" :class="isActive ? 'col-lg-6' : 'col-lg-3 col-xl-2'" v-for="fdata in filteredData">
                        <div>
                        <div class="card card-supplier h-100" :class="fdata.type ? 'border-green' : ''" >
                            <div class="card-body text-center">
                                <a class="logo" :href="'//schnap.com.au/'+brandMaps[fdata.id]?.seo_name" target="_blank">
                                    <img
                                        class="rounded-circle"
                                        :class="fdata.type ? '' : ''"
                                        :src="brandMaps[fdata.id]?.image_pair?.icon?.https_image_path || '//placehold.co/60'"
                                    >
                                </a>
                                <h6 class="mt-2 card-title mb-0 text-truncate"><< fdata.name >></h6>
                                <small class="text-muted smaller">#<< fdata.type ? "S-" : "B-" >><< fdata.id >></small>
                                <div>
                                    <div class="mt-2 mb-2">
                                        <a class="icon icon-pull" @click="startPy('pull', fdata)"><i class="bi bi-cloud-download"></i></a>
                                        <a class="icon icon-push" @click="startPy('push', fdata)"><i class="bi bi-cloud-upload"></i></a>
                                        <a class="icon icon-kill" @click="kill(fdata)"><i class="bi bi-stop-circle"></i></a>
                                    </div>
                                    <div role="group" class="btn-group">
                                        <a class="btn btn-outline-secondary" target="_blank" :href="'https://www.schnap.com.au/sepadmin.php?dispatch=products.manage&status=A&feature_variants[' + (fdata.type ? 29 : 7) + '][0]=' + fdata.id">
                                            &nbsp;A&nbsp;
                                        </a>
                                        <a class="btn btn-outline-secondary" target="_blank" :href="'https://www.schnap.com.au/sepadmin.php?dispatch=products.manage&status=H&feature_variants[' + (fdata.type ? 29 : 7) + '][0]=' + fdata.id">
                                            &nbsp;H&nbsp;
                                        </a>
                                        <a class="btn btn-outline-secondary" target="_blank" :href="'https://www.schnap.com.au/sepadmin.php?dispatch=products.manage&status=R&feature_variants[' + (fdata.type ? 29 : 7) + '][0]=' + fdata.id">
                                            &nbsp;R&nbsp;
                                        </a>
                                    </div>
                                    <hr>
                                    <div class="smaller">
                                        << stats.cscart[(fdata.type ? "s" : "b")][fdata.id]?.total_products || "-" >> / << stats.masterlist[(fdata.type ? "s" : "b")][fdata.id]?.total_products || "-" >>
                                    </div>
                                </div>
                            </div>
                            </div>
                        </div>
                    </div>
                </div>
                <div v-if="!filteredData.length" class="mt-4">
                    <div class="alert alert-warning">No suppliers found...</div>
                </div>
            </div>
        </div>
        <div class="content-right" :class="{ active: isActive }">
            <div class="progress">
                <div class="progress-bar bg-success progress-bar-animated"
                     role="progressbar"
                     :style="{ width: progressPercent + '%' }">
                </div>
                <span><< progressPercent >>%</span>
                <i class="bi bi-arrow-left-right full" @click="isActive = !isActive"></i>
                <i class="bi bi-stop-circle stop" @click="kill(currentData)"></i>
            </div>
            <div class="log scroll-box">
                <div v-for="line in logs" class="d-flex">
                    <div class="me">=>&nbsp;</div>
                    <div class="flex-grow-1"><< line >></div>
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

<script>
new Vue({
    el: '#app',
    delimiters: ["<<", ">>"],
    data: {
        isActive: false,
        currentData: null,
        commands: [
            {
                name: 'Masterlist',
                type: 'master-list',
            },
            {
                name: 'Brands',
                type: 'brand',
            },
            {
                name: 'Categories',
                type: 'category',
            }
        ],
        filter: {
            status: "%"
        },
        suppliers: [],
        stats: {
            masterlist: {
                s:[],
                b:[]
            },
            cscart: {
                s:[],
                b:[]
            }
        },
        brands: [],
        brandMaps: [],
        filteredData: [],
        filteredBrands: [],
        q: '',
        eventSource: null,
        logs: [],
        progressPercent: 0,
        progressText: ''
    },
    mounted() {
        this.getSuppliers();
        this.getBrands();
        this.getStats();
    },
    methods: {
        getStats() {
            axios.get('./api/stats', {
                headers: { 'Authorization': `Bearer {{ session('token') }}` }
            })
            .then(resp => {
                this.stats.cscart.s = Object.fromEntries(
                    resp.data[0].map(item => [item.id, item])
                );

                this.stats.masterlist.s = Object.fromEntries(
                    resp.data[1].map(item => [item.id, item])
                );

                this.stats.cscart.b = Object.fromEntries(
                    resp.data[2].map(item => [item.id, item])
                );

                this.stats.masterlist.b = Object.fromEntries(
                    resp.data[3].map(item => [item.id, item])
                );
            })
            .catch(error => {
                console.error('Failed to load suppliers:', error);
                if (error.response && error.response.status === 401) {
                    window.location.href = "./login";
                }
            });
        },
        getBrands() {
            axios.get('./api/brands', {
                headers: { 'Authorization': `Bearer {{ session('token') }}` }
            })
            .then(resp => {
                this.brands = resp.data.map(s => ({ ...s, pid: null, type: false }));
                this.filterData()

                this.brandMaps = Object.fromEntries(
                    this.brands.map(item => [item.id, item])
                );
            })
            .catch(error => {
                console.error('Failed to load suppliers:', error);
                if (error.response && error.response.status === 401) {
                    window.location.href = "./login";
                }
            });
        },
        getSuppliers() {
            axios.get('./api/suppliers', {
                headers: { 'Authorization': `Bearer {{ session('token') }}` }
            })
            .then(resp => {
                this.suppliers = resp.data.map(s => ({ ...s, pid: null, type: true }));
                this.filterData()
            })
            .catch(error => {
                console.error('Failed to load suppliers:', error);
                if (error.response && error.response.status === 401) {
                    window.location.href = "./login";
                }
            });
        },
        filterData() {
            const keyword = this.q.toLowerCase();
            this.filteredData = [...this.suppliers, ...this.brands].filter(s =>
                (s.name.toLowerCase().includes(keyword) || s.id?.toString().includes(keyword)) && ((!s.type && this.filter.status == "B") || (s.type && this.filter.status == "S") || (this.filter.status == "%"))
            ).sort(
              (a, b) => a.name.localeCompare(b.name)
            );
        },
        startPy(type, fdata) {
            if (this.eventSource) this.eventSource.close();
            this.logs = [];
            this.progressPercent = 0;
            this.progressText = '';
            this.currentData = fdata;

            filter = fdata.id
                ? (fdata.type ? 'suplier' : 'brand')+"_id="+fdata.id
                : ""

            const token = `{{ session('token') }}`;
            const url = `./api/py?${filter}&type=${type}&token=${token}`;

            this.eventSource = new EventSource(url);

            this.eventSource.onmessage = (e) => {
                let msg = e.data.trim();
                if (!msg) return;

                try {
                    const obj = JSON.parse(msg);
                    const { cur_item, total_items, message } = obj;

                    if (cur_item && total_items) {
                        this.progressPercent = Math.round((cur_item / total_items) * 100);
                        this.progressText = `${cur_item} / ${total_items}`;
                    }

                    msg = message ? message : JSON.stringify(obj);
                } catch {}

                this.logs.unshift(msg);
                this.$nextTick(
                    //() => document.querySelector('.log').scrollTop = 0
                );
            };

            this.eventSource.addEventListener('start', () => {
                this.logs.unshift('Process started.');
                this.progressPercent = 1;
            });

            this.eventSource.addEventListener('pid', (e) => {
                console.log('PID:', e.data);
                fdata.pid = e.data;
            });

            this.eventSource.addEventListener('done', () => {
                this.logs.unshift('Process completed.');
                this.progressPercent = 100;
                this.eventSource.close();
            });

            this.eventSource.onerror = (err) => {
                console.warn('Stream error:', err);
                this.logs.unshift('Stream error or closed');
                this.eventSource.close();
            };
        },
        kill(fdata) {
            if (!fdata.pid) {
                console.log('No PID available to kill.');
                return;
            }

            axios.get(`./api/kill/${fdata.pid}`, {
                headers: { 'Authorization': `Bearer {{ session('token') }}` }
            })
            .then(resp => console.log(resp.data.message))
            .catch(err => console.log(err.response?.data?.error || 'Failed to kill process'));
        }
    }
});
</script>
@endsection
