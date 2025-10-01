// API Configuration
// This automatically detects the environment and sets the appropriate base URL

const getApiBaseUrl = () => {
  // Check if we're in development (localhost)
  if (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1') {
    // In development, use the backend server URL
    return 'http://127.0.0.1:5000';
  }
  
  // In production, use relative URLs (same domain)
  return '';
};

export const API_BASE_URL = getApiBaseUrl();

// Helper function to build full API URLs
export const buildApiUrl = (endpoint) => {
  // Remove leading slash if present to avoid double slashes
  const cleanEndpoint = endpoint.startsWith('/') ? endpoint.slice(1) : endpoint;
  return `${API_BASE_URL}/${cleanEndpoint}`;
};

// Pre-built API endpoints
export const API_ENDPOINTS = {
  AUTH: {
    ME: buildApiUrl('/auth/me'),
    GOOGLE: buildApiUrl('/auth/google'),
    LOGOUT: buildApiUrl('/auth/logout'),
    VERIFY_TOKEN: buildApiUrl('/auth/verify-token')
  },
  GENERATE: {
    STREAM: buildApiUrl('/generate/stream'),
    ONCE: buildApiUrl('/generate')
  },
  PROJECTS: {
    LIST: buildApiUrl('/projects'),
    GET: (id) => buildApiUrl(`/projects/${id}`),
    UPDATE_FILE: (id, filePath) => buildApiUrl(`/projects/${id}/files/${filePath}`)
  }
};

export default API_BASE_URL;
