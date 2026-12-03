const BACKEND = 'https://playsouthwales.onrender.com';

export default {
    async fetch(request: Request): Promise<Response> {
        const url = new URL(request.url);
        return fetch(new Request(BACKEND + url.pathname + url.search, request));
    },
};