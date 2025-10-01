# Development Guide

This application is designed to work in both local development and production environments automatically.

## Local Development Setup

### Backend (Python Flask)
1. Install Python dependencies:
   ```bash
   pip install -r requirements.txt
   ```

2. Set up environment variables (create a `.env` file):
   ```env
   SECRET_KEY=your-secret-key
   GOOGLE_CLIENT_ID=your-google-client-id
   GOOGLE_CLIENT_SECRET=your-google-client-secret
   GOOGLE_REDIRECT_URI=http://127.0.0.1:5000/auth/google/callback
   MONGO_URI=your-mongodb-connection-string
   ANTHROPIC_API_KEY=your-anthropic-api-key
   ```

3. Run the backend server:
   ```bash
   python app.py
   ```
   The backend will be available at `http://127.0.0.1:5000`

### Frontend (React)
1. Navigate to the frontend directory:
   ```bash
   cd frontend
   ```

2. Install dependencies:
   ```bash
   npm install
   ```

3. Start the development server:
   ```bash
   npm start
   ```
   The frontend will be available at `http://localhost:3000`

### How It Works Locally
- The frontend automatically detects that it's running on `localhost` or `127.0.0.1`
- API calls are automatically routed to `http://127.0.0.1:5000` (your backend server)
- CORS is configured to allow requests from localhost ports

## Production Deployment

### Single Repository Deployment
When deployed as a single repository (e.g., on Heroku, Railway, etc.):

1. The Flask backend serves both the API endpoints and the static React frontend files
2. API calls automatically use relative URLs (same domain)
3. No CORS issues since everything is served from the same domain

### Environment Detection
The application automatically detects the environment:
- **Local Development**: Uses `http://127.0.0.1:5000` for API calls
- **Production**: Uses relative URLs (same domain)

## API Configuration

The API configuration is handled in `frontend/src/config/api.js`:

```javascript
// Automatically detects environment and sets appropriate base URL
const getApiBaseUrl = () => {
  if (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1') {
    return 'http://127.0.0.1:5000';  // Local development
  }
  return '';  // Production (relative URLs)
};
```

## Troubleshooting

### Local Development Issues
- Make sure the backend is running on `http://127.0.0.1:5000`
- Check that CORS is properly configured for your frontend port
- Verify environment variables are set correctly

### Production Issues
- Ensure the Flask app is configured to serve static files from the `frontend/build` directory
- Check that all environment variables are set in your production environment
- Verify that the frontend build files are properly generated and included

## File Structure
```
├── app.py                    # Flask backend server
├── frontend/
│   ├── src/
│   │   ├── config/
│   │   │   └── api.js        # API configuration
│   │   └── pages/
│   │       ├── HomePage.js   # Uses API_ENDPOINTS
│   │       ├── AuthCallback.js # Uses API_ENDPOINTS
│   │       └── AIBuilderPage.js # Uses API_ENDPOINTS
│   └── build/                # Production build files
└── requirements.txt
```
