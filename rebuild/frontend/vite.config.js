import react from "@vitejs/plugin-react";

export default {
    // Let Vite transform React's JSX and update the page while we develop
    plugins: [react()],

    server: {
        proxy: {
            // Send requests with these URL prefixes to our Python server on port 8000
            "/health": "http://127.0.0.1:8000",
            "/what": "http://127.0.0.1:8000",
            "/api": "http://127.0.0.1:8000",
        },
    },
};
