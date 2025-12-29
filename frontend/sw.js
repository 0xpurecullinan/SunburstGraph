/**
 * Service Worker for Wikipedia Sunburst Explorer
 * Provides offline caching and faster repeat visits
 */

const CACHE_NAME = 'sunburst-v1';
const STATIC_ASSETS = [
    '/frontend/index.html',
    '/frontend/index.css',
    '/frontend/sunburst.js',
    '/frontend/manifest.json'
];

// Large data file - cache separately with different strategy
const DATA_CACHE = 'sunburst-data-v1';
const DATA_URL = '/backend/sunburst_data_with_entities.json';

/**
 * Install: Cache static assets
 */
self.addEventListener('install', (event) => {
    console.log('[SW] Installing service worker...');
    event.waitUntil(
        caches.open(CACHE_NAME)
            .then((cache) => {
                console.log('[SW] Caching static assets');
                return cache.addAll(STATIC_ASSETS);
            })
            .then(() => self.skipWaiting())
    );
});

/**
 * Activate: Clean up old caches
 */
self.addEventListener('activate', (event) => {
    console.log('[SW] Activating service worker...');
    event.waitUntil(
        caches.keys()
            .then((cacheNames) => {
                return Promise.all(
                    cacheNames
                        .filter((name) => name !== CACHE_NAME && name !== DATA_CACHE)
                        .map((name) => {
                            console.log('[SW] Deleting old cache:', name);
                            return caches.delete(name);
                        })
                );
            })
            .then(() => self.clients.claim())
    );
});

/**
 * Fetch: Network-first for data, cache-first for static assets
 */
self.addEventListener('fetch', (event) => {
    const url = new URL(event.request.url);
    
    // Data file: Network first, fall back to cache
    if (url.pathname.includes('sunburst_data')) {
        event.respondWith(
            fetch(event.request)
                .then((response) => {
                    // Clone and cache the fresh data
                    const responseClone = response.clone();
                    caches.open(DATA_CACHE)
                        .then((cache) => cache.put(event.request, responseClone));
                    return response;
                })
                .catch(() => {
                    console.log('[SW] Network failed, serving cached data');
                    return caches.match(event.request);
                })
        );
        return;
    }
    
    // Static assets: Cache first, fall back to network
    event.respondWith(
        caches.match(event.request)
            .then((cachedResponse) => {
                if (cachedResponse) {
                    return cachedResponse;
                }
                return fetch(event.request)
                    .then((response) => {
                        // Don't cache non-GET or external requests
                        if (event.request.method !== 'GET' || !url.origin.includes(self.location.origin)) {
                            return response;
                        }
                        // Cache the new resource
                        const responseClone = response.clone();
                        caches.open(CACHE_NAME)
                            .then((cache) => cache.put(event.request, responseClone));
                        return response;
                    });
            })
    );
});

/**
 * Handle messages from main thread
 */
self.addEventListener('message', (event) => {
    if (event.data === 'skipWaiting') {
        self.skipWaiting();
    }
});
