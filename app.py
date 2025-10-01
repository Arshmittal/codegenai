from flask import Flask, request, jsonify, session, redirect, url_for, Response
from werkzeug.middleware.proxy_fix import ProxyFix
from flask_cors import CORS
from authlib.integrations.flask_client import OAuth
import os
from datetime import datetime, timedelta
import jwt
import pymongo
from bson import ObjectId
import secrets
import subprocess
import json
import re
import anthropic
import base64
from urllib.parse import urlencode
from dotenv import load_dotenv

app = Flask(__name__, static_folder="../frontend/build")
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_port=1)

# Load environment variables from .env if present
load_dotenv()
app.secret_key = os.getenv('SECRET_KEY', secrets.token_hex(32))

# CORS configuration
FRONTEND_URL = os.getenv('FRONTEND_URL', 'http://localhost:3000')
# Allow both local development and production origins
ALLOWED_ORIGINS = [
    'http://localhost:3000',
    'http://127.0.0.1:3000', 
    'http://localhost:3001',
    'http://127.0.0.1:3001',
    '*'  # Allow all origins for production
]
CORS(app, origins=ALLOWED_ORIGINS, supports_credentials=True)

# OAuth and MongoDB configurations (same as original)
oauth = OAuth(app)
GOOGLE_REDIRECT_URI = os.getenv(
    'GOOGLE_REDIRECT_URI',
    'https://codegen-backend-ww10.onrender.com/auth/google/callback'
)

google = oauth.register(
    name='google',
    client_id=os.getenv('GOOGLE_CLIENT_ID'),
    client_secret=os.getenv('GOOGLE_CLIENT_SECRET'),
    server_metadata_url='https://accounts.google.com/.well-known/openid-configuration',
    redirect_uri=GOOGLE_REDIRECT_URI,
    client_kwargs={'scope': 'openid email profile'}
)

MONGO_URI = os.getenv('MONGO_URI', 'mongodb://localhost:27017/codegen_ai')
client = pymongo.MongoClient(MONGO_URI)
db = client.codegen_ai
users_collection = db.users
projects_collection = db.projects

# JWT configuration
JWT_SECRET = os.getenv('JWT_SECRET', secrets.token_hex(32))
JWT_ALGORITHM = 'HS256'
JWT_EXPIRATION = timedelta(days=30)

# Anthropic configuration
ANTHROPIC_API_KEY = os.getenv('ANTHROPIC_API_KEY')
ANTHROPIC_MODEL = os.getenv('ANTHROPIC_MODEL', "claude-3-7-sonnet-20250219")  # Default to latest Sonnet

# Frontend configuration (already set above for CORS)

def generate_token(user_data):
    """Generate JWT token for user"""
    payload = {
        'user_id': str(user_data['_id']),
        'email': user_data['email'],
        'exp': datetime.utcnow() + JWT_EXPIRATION,
        'iat': datetime.utcnow()
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)

def verify_token(token):
    """Verify JWT token"""
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        return payload
    except (jwt.ExpiredSignatureError, jwt.InvalidTokenError):
        return None

def get_frontend_url():
    """Get the appropriate frontend URL based on the request origin"""
    origin = request.headers.get('Origin', '')
    
    # If request comes from localhost, use localhost frontend
    if 'localhost' in origin or '127.0.0.1' in origin:
        return origin
    
    # Otherwise, use relative URLs for production
    return ''

# Key improvements for your Flask backend

# 1. IMPROVED PROMPT FUNCTION
def build_generation_prompt(app_description: str) -> str:
    """Build a more specific prompt for reliable JSON generation"""
    return f"""You are an expert React developer. Create a complete React application based on this description: {app_description}

CRITICAL JSON FORMAT REQUIREMENTS:
1. Return ONLY a valid JSON object - no explanations, no markdown, no backticks
2. Use proper JSON string escaping (\\n for newlines, \\" for quotes, \\\\ for backslashes)
3. Do NOT use base64 encoding - return raw code as properly escaped JSON strings
4. Ensure all JSON strings are properly terminated and escaped

Return this EXACT JSON structure:
{{
  "files": {{
    "package.json": "{{...proper JSON string...}}",
    "public/index.html": "<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\"><meta name=\"theme-color\" content=\"#000000\"><title>React App</title><script src=\\\"https://cdn.tailwindcss.com\\\"></script></head><body><noscript>You need to enable JavaScript to run this app.</noscript><div id=\"root\"></div></body></html>",
    "src/index.js": "import React from 'react';\\nimport ReactDOM from 'react-dom/client';\\nimport './index.css';\\nimport App from './App';\\n\\nconst root = ReactDOM.createRoot(document.getElementById('root'));\\nroot.render(<App />);",
    "src/App.js": "import React from 'react';...",
    "src/components/Layout.jsx": "import React from 'react';...",
    "src/pages/Home.jsx": "import React from 'react';...",
    "src/index.css": "/* Tailwind is loaded via CDN, custom styles here */"
  }},
  "structure": {{
    "name": "App Name",
    "description": "Brief description",
    "main_route": "/",
    "features": ["feature1", "feature2"],
    "tech_stack": ["React", "React Router", "Tailwind CSS"]
  }}
}}

MANDATORY FILE REQUIREMENTS:
- package.json: Include React 18+, React Router v6, Tailwind CSS
- public/index.html: Must include Tailwind CDN script, NO <link> tag for CSS
- src/index.js: Must import './index.css' - this is where CSS loads
- src/App.js: Main App component with routing
- src/components/Layout.jsx: Layout component
- src/pages/Home.jsx: Home page component
- src/index.css: Can contain custom styles (Tailwind loaded via CDN)
- DO NOT generate tailwind.config.js or postcss.config.js (CDN approach)

For Tailwind CSS:
- Use CDN approach: <script src="https://cdn.tailwindcss.com"></script> in HTML
- DO NOT include @tailwind directives in CSS
- CSS file is for custom styles only

CODE QUALITY REQUIREMENTS:
- Use functional components with hooks
- Include proper error boundaries
- Add loading states where needed
- Use modern React patterns
- Include proper imports/exports
- Add basic responsive design
- Use Tailwind CSS classes extensively for styling
- Ensure all components have proper Tailwind classes (bg-, text-, p-, m-, flex, etc.)
- Make the UI visually appealing with proper spacing, colors, and layout

ENSURE PERFECT JSON:
- Every string must be properly escaped
- No trailing commas
- All brackets and braces must be balanced
- Test JSON validity before returning"""

# 2. IMPROVED JSON REPAIR FUNCTION (without base64)
def repair_generated_json(raw_text: str) -> str:
    """Attempt to repair malformed JSON without base64 encoding"""
    try:
        if not ANTHROPIC_API_KEY:
            return ""
        
        client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
        if not hasattr(client, 'messages'):
            return ""

        instruction = """You will receive malformed JSON that was intended to be a React app structure. 
Fix it to be valid JSON with this exact structure:

{
  "files": {
    "package.json": "properly escaped JSON string containing package.json content",
    "public/index.html": "properly escaped HTML string",
    "src/index.js": "properly escaped JavaScript string",
    "src/App.js": "properly escaped React component string",
    "src/components/Layout.jsx": "properly escaped React component string",
    "src/pages/Home.jsx": "properly escaped React component string"
  },
  "structure": {
    "name": "string",
    "description": "string", 
    "main_route": "string",
    "features": ["array", "of", "strings"],
    "tech_stack": ["array", "of", "strings"]
  }
}

CRITICAL RULES:
- Return ONLY valid JSON, no explanations
- Properly escape all strings (use \\n for newlines, \\" for quotes, \\\\ for backslashes)
- Do NOT use base64 encoding
- Keep the original code content, just fix JSON formatting
- Ensure all brackets/braces are balanced
- Remove any trailing commas"""

        messages = [
            {"role": "system", "content": instruction},
            {"role": "user", "content": raw_text}
        ]
        
        resp = client.messages.create(
            model=ANTHROPIC_MODEL,
            max_tokens=8000,
            temperature=0.0,
            messages=messages
        )
        
        parts = []
        for block in getattr(resp, 'content', []) or []:
            text = getattr(block, 'text', None)
            if isinstance(text, str):
                parts.append(text)
            elif isinstance(block, dict):
                maybe_text = block.get('text')
                if isinstance(maybe_text, str):
                    parts.append(maybe_text)
        
        return "".join(parts) if parts else ""
    except Exception as e:
        print(f"Repair function error: {e}")
        return ""

# 3. IMPROVED JSON PARSING FUNCTION
def parse_generated_json(raw_text: str):
    """Enhanced JSON parser with better error handling"""
    if not isinstance(raw_text, str):
        return None, 'Output is not a string'

    text = raw_text.strip()
    
    # Remove any markdown code fences
    text = re.sub(r'^```[a-zA-Z]*\n?', '', text, flags=re.MULTILINE)
    text = re.sub(r'\n?```$', '', text)
    
    # Find JSON boundaries more precisely
    start_idx = -1
    brace_count = 0
    
    for i, char in enumerate(text):
        if char == '{':
            if start_idx == -1:
                start_idx = i
            brace_count += 1
        elif char == '}':
            brace_count -= 1
            if brace_count == 0 and start_idx != -1:
                json_str = text[start_idx:i+1]
                break
    else:
        return None, 'No complete JSON object found'
    
    try:
        # Try direct parsing first
        parsed = json.loads(json_str)
        
        # Validate structure
        if not isinstance(parsed.get('files'), dict):
            return None, 'Invalid structure: files must be an object'
        if not isinstance(parsed.get('structure'), dict):
            return None, 'Invalid structure: structure must be an object'
            
        return parsed, None
        
    except json.JSONDecodeError as e:
        # Try to fix common JSON issues
        try:
            # Fix trailing commas
            fixed = re.sub(r',(\s*[}\]])', r'\1', json_str)
            
            # Fix unescaped quotes (basic attempt)
            # This is tricky and might need more sophisticated handling
            
            parsed = json.loads(fixed)
            return parsed, None
            
        except json.JSONDecodeError as e2:
            return None, f'JSON parsing failed: {str(e2)}'

# 4. REMOVE BASE64 DECODING FUNCTION
# Remove the maybe_decode_base64_files function entirely as we're not using base64
def post_process_files(files_dict):
    """Post-process generated files to ensure CDN compatibility"""
    
    # Ensure HTML is correct
    if 'public/index.html' in files_dict:
        html = files_dict['public/index.html']
        
        # Add Tailwind CDN if missing
        if 'tailwindcss' not in html:
            html = html.replace('</head>', '  <script src="https://cdn.tailwindcss.com"></script>\n</head>')
        
        # Remove CSS link tags
        html = re.sub(r'<link[^>]*href=["\']/src/index\.css["\'][^>]*>', '', html, flags=re.IGNORECASE)
        
        files_dict['public/index.html'] = html
    
    # Ensure index.js imports CSS
    if 'src/index.js' in files_dict:
        js = files_dict['src/index.js']
        if './index.css' not in js:
            # Add import after React import
            js = re.sub(
                r"(import React[^;]+;)",
                r"\1\nimport './index.css';",
                js,
                count=1
            )
            files_dict['src/index.js'] = js
    
    # Clean CSS file
    if 'src/index.css' in files_dict:
        css = files_dict['src/index.css']
        # Remove Tailwind directives
        css = re.sub(r'@tailwind[^;]+;', '', css)
        files_dict['src/index.css'] = css.strip() or '/* Custom styles */'
    
    # Remove unnecessary files
    files_dict.pop('tailwind.config.js', None)
    files_dict.pop('postcss.config.js', None)
    
    return files_dict
# 5. IMPROVED VALIDATION FUNCTION
def validate_generated_files(files_dict):
    """Enhanced file validation for CDN-based Tailwind"""
    if not isinstance(files_dict, dict):
        return False, "Files must be a dictionary"
    
    required_files = [
        'package.json',
        'src/App.js', 
        'src/index.js',
        'public/index.html',
        'src/index.css'
    ]
    
    missing_files = [f for f in required_files if f not in files_dict]
    if missing_files:
        return False, f"Missing required files: {', '.join(missing_files)}"
    
    # Validate HTML has Tailwind CDN and NO CSS link
    html_content = files_dict.get('public/index.html', '')
    if 'tailwindcss' not in html_content:
        return False, "HTML must include Tailwind CDN script"
    if '/src/index.css' in html_content or 'index.css' in html_content:
        # Remove any CSS link tags from HTML
        html_content = re.sub(r'<link[^>]*href=["\']/src/index\.css["\'][^>]*>', '', html_content, flags=re.IGNORECASE)
        files_dict['public/index.html'] = html_content
    
    # Validate src/index.js imports CSS
    index_js = files_dict.get('src/index.js', '')
    if './index.css' not in index_js and './index.css' not in index_js:
        # Add CSS import if missing
        if 'import React' in index_js:
            index_js = index_js.replace(
                "import React from 'react';",
                "import React from 'react';\nimport './index.css';"
            )
            files_dict['src/index.js'] = index_js
    
    # Update CSS file to remove Tailwind directives (since using CDN)
    css_content = files_dict.get('src/index.css', '')
    if '@tailwind' in css_content:
        # Remove Tailwind directives, keep only custom CSS
        css_content = re.sub(r'@tailwind[^;]+;', '', css_content)
        css_content = '/* Custom styles */\n' + css_content.strip()
        files_dict['src/index.css'] = css_content
    
    # Remove tailwind.config.js and postcss.config.js (not needed for CDN)
    files_dict.pop('tailwind.config.js', None)
    files_dict.pop('postcss.config.js', None)
    
    # Update package.json to remove Tailwind dependencies
    try:
        package_json = json.loads(files_dict.get('package.json', '{}'))
        dev_deps = package_json.get('devDependencies', {})
        
        # Remove Tailwind-related dependencies (using CDN instead)
        for dep in ['tailwindcss', 'autoprefixer', 'postcss']:
            dev_deps.pop(dep, None)
        
        files_dict['package.json'] = json.dumps(package_json, indent=2)
    except:
        pass
    
    return True, "All files validated successfully"
def token_required(f):
    def decorated(*args, **kwargs):
        token = request.headers.get('Authorization')
        if not token:
            return jsonify({'message': 'Token is missing'}), 401
        
        try:
            if token.startswith('Bearer '):
                token = token[7:]
            
            payload = verify_token(token)
            if not payload:
                return jsonify({'message': 'Token is invalid or expired'}), 401
            
            user = users_collection.find_one({'_id': ObjectId(payload['user_id'])})
            if not user:
                return jsonify({'message': 'User not found'}), 401
            
            request.current_user = user
            
        except Exception as e:
            return jsonify({'message': 'Token is invalid'}), 401
        
        return f(*args, **kwargs)
    
    decorated.__name__ = f.__name__
    return decorated


def enhance_generated_structure(structure_dict, app_description):
    """Enhance the structure metadata"""
    if not isinstance(structure_dict, dict):
        structure_dict = {}
    
    # Set defaults if not present
    structure_dict.setdefault('name', 'Generated App')
    structure_dict.setdefault('description', app_description[:100] + '...' if len(app_description) > 100 else app_description)
    structure_dict.setdefault('main_route', '/')
    structure_dict.setdefault('features', [])
    structure_dict.setdefault('tech_stack', ['React', 'React Router', 'Tailwind CSS'])
    structure_dict.setdefault('created_at', datetime.utcnow().isoformat())
    
    return structure_dict

# 5. GENERATE CODE WITH ANTHROPIC STREAMING FUNCTION
def generate_code_with_anthropic_streaming(prompt, model=None):
    """Generate code using Anthropic Claude Messages API (non-streaming).
    
    Simplified to use the default Messages API only. Emits a single
    completion chunk via the streaming interface for compatibility.
    """
    try:
        if not ANTHROPIC_API_KEY:
            yield {"type": "error", "content": "Error: Anthropic API key not configured"}
            return

        try:
            client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
        except Exception as e:
            yield {"type": "error", "content": f"Error: Failed to initialize Anthropic client: {str(e)}"}
            return

        if not hasattr(client, 'messages'):
            yield {"type": "error", "content": "Error: Anthropic Messages API not available in installed SDK. Please upgrade the 'anthropic' package."}
            return

        use_model = model or ANTHROPIC_MODEL

        # Build minimal messages payload
        payload_messages = [{"role": "user", "content": prompt}]

        try:
            message = client.messages.create(
                model=use_model,
                max_tokens=8000,
                temperature=0.1,
                messages=payload_messages
            )

            # Extract text from the content blocks
            parts = []
            for block in getattr(message, 'content', []) or []:
                text = getattr(block, 'text', None)
                if isinstance(text, str):
                    parts.append(text)
                elif isinstance(block, dict):
                    maybe_text = block.get('text')
                    if isinstance(maybe_text, str):
                        parts.append(maybe_text)
            full_text = "".join(parts) if parts else (getattr(message, 'text', '') or '')

            yield {"type": "complete", "content": full_text}
        except Exception as e:
            yield {"type": "error", "content": f"Error: {str(e)}"}
            return

    except Exception as e:
        yield {"type": "error", "content": f"Error: {str(e)}"}

# Additional debugging endpoint to test JSON generation


@app.route('/generate/stream', methods=['POST'])
@token_required
def generate_code_stream():
    """Enhanced streaming code generation endpoint with better error handling"""
    try:
        data = request.get_json() or {}
        app_description = data.get('app_description', '')
        app_type = data.get('app_type', 'react')
        
        if not app_description:
            return jsonify({'error': 'App description is required'}), 400

        current_user = request.current_user
        user_id = str(current_user['_id'])
        
        print(f"[STREAM] Starting generation for user {user_id}")
        print(f"[STREAM] Description: {app_description[:100]}...")

        def event_stream():
            try:
                # Send initial progress
                yield 'event: progress\n'
                yield 'data: {"step": 1, "total": 8, "message": "Initializing code generation..."}\n\n'

                # Build improved prompt
                prompt = build_generation_prompt(app_description)
                
                yield 'event: progress\n'
                yield 'data: {"step": 2, "total": 8, "message": "Analyzing requirements..."}\n\n'

                # Generate with improved streaming
                yield 'event: progress\n'
                yield 'data: {"step": 3, "total": 8, "message": "Generating React components..."}\n\n'

                full_response = ""
                
                for chunk_data in generate_code_with_anthropic_streaming(prompt):
                    if chunk_data["type"] == "complete":
                        full_response = chunk_data["content"]
                        break
                    elif chunk_data["type"] == "error":
                        raise Exception(chunk_data["content"])

                print(f"[STREAM] Generation complete. Response length: {len(full_response)}")

                yield 'event: progress\n'
                yield 'data: {"step": 5, "total": 8, "message": "Parsing generated code..."}\n\n'

                # Parse JSON with improved error handling
                parsed_output, parse_error = parse_generated_json(full_response)
                
                if not parsed_output:
                    print(f"[STREAM] Parse failed: {parse_error}. Attempting repair...")
                    repaired = repair_generated_json(full_response)
                    if repaired:
                        parsed_output, parse_error = parse_generated_json(repaired)
                        if parsed_output:
                            full_response = repaired
                            print("[STREAM] Successfully repaired JSON")
                
                # If still no parsed output, this is a critical error - don't fallback
                if not parsed_output:
                    error_msg = f"Failed to generate valid JSON structure: {parse_error}"
                    print(f"[STREAM] Critical error: {error_msg}")
                    yield 'event: error\n'
                    yield f'data: {{"error": "{error_msg}", "type": "json_parse_error"}}\n\n'
                    return

                files = parsed_output.get('files', {})
                structure = parsed_output.get('structure', {})

                print(f"[STREAM] Parsed {len(files)} files: {list(files.keys())}")

                yield 'event: progress\n'
                yield 'data: {"step": 6, "total": 8, "message": "Validating application files..."}\n\n'

                # Validate files
                is_valid, validation_message = validate_generated_files(files)
                if not is_valid:
                    print(f"[STREAM] Validation failed: {validation_message}")
                    yield 'event: error\n'
                    yield f'data: {{"error": "{validation_message}", "type": "validation_error"}}\n\n'
                    return
                
                print("[STREAM] Files validated successfully")
                
                # Enhance structure
                structure = enhance_generated_structure(structure, app_description)

                yield 'event: progress\n'
                yield 'data: {"step": 7, "total": 8, "message": "Saving project to database..."}\n\n'

                # Save to database
                project_data = {
                    'user_id': user_id,
                    'app_description': app_description,
                    'app_type': app_type,
                    'generated_files': files,
                    'structure': structure,
                    'created_at': datetime.utcnow(),
                    'updated_at': datetime.utcnow(),
                    'status': 'generated',
                    'file_count': len(files),
                    'validation_status': 'valid'
                }

                result = projects_collection.insert_one(project_data)
                project_id = str(result.inserted_id)

                # Update user project count
                users_collection.update_one(
                    {'_id': ObjectId(user_id)},
                    {'$inc': {'projects_count': 1}}
                )

                print(f"[STREAM] Project saved with ID: {project_id}")

                yield 'event: progress\n'
                yield 'data: {"step": 8, "total": 8, "message": "Application ready!"}\n\n'

                # Send final result
                result_data = {
                    'project_id': project_id,
                    'files': files,
                    'structure': structure,
                    'validation': {
                        'status': 'valid',
                        'message': validation_message
                    },
                    'stats': {
                        'file_count': len(files),
                        'total_lines': sum(content.count('\n') + 1 for content in files.values() if isinstance(content, str))
                    },
                    'message': 'Application generated successfully!'
                }

                yield 'event: done\n'
                yield f'data: {json.dumps(result_data)}\n\n'
                
                print("[STREAM] Stream completed successfully")

            except Exception as e:
                print(f"[STREAM] Error in stream: {e}")
                import traceback
                traceback.print_exc()
                
                error_data = {
                    'error': str(e),
                    'type': 'generation_error',
                    'timestamp': datetime.utcnow().isoformat()
                }
                
                yield 'event: error\n'
                yield f'data: {json.dumps(error_data)}\n\n'

        headers = {
            'Content-Type': 'text/event-stream',
            'Cache-Control': 'no-cache',
            'Connection': 'keep-alive',
            'X-Accel-Buffering': 'no'
        }
        
        return Response(event_stream(), headers=headers)

    except Exception as e:
        print(f"[STREAM] Top-level error: {e}")
        return jsonify({'error': str(e)}), 500




@app.route('/projects', methods=['GET'])
@token_required
def get_user_projects():
    """Get all projects for the current user"""
    try:
        user_id = str(request.current_user['_id'])
        page = int(request.args.get('page', 1))
        limit = int(request.args.get('limit', 10))
        skip = (page - 1) * limit

        # Get projects with pagination
        projects_cursor = projects_collection.find(
            {'user_id': user_id}
        ).sort('created_at', -1).skip(skip).limit(limit)

        projects = []
        for project in projects_cursor:
            project_data = {
                'id': str(project['_id']),
                'app_description': project['app_description'],
                'app_type': project.get('app_type', 'react'),
                'structure': project.get('structure', {}),
                'file_count': project.get('file_count', len(project.get('generated_files', {}))),
                'status': project.get('status', 'unknown'),
                'created_at': project['created_at'].isoformat(),
                'updated_at': project.get('updated_at', project['created_at']).isoformat()
            }
            projects.append(project_data)

        # Get total count for pagination
        total_count = projects_collection.count_documents({'user_id': user_id})

        return jsonify({
            'projects': projects,
            'pagination': {
                'current_page': page,
                'total_pages': (total_count + limit - 1) // limit,
                'total_count': total_count,
                'has_next': page * limit < total_count,
                'has_prev': page > 1
            }
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/projects/<project_id>', methods=['GET'])
@token_required
def get_project(project_id):
    """Get a specific project with all files"""
    try:
        user_id = str(request.current_user['_id'])
        
        project = projects_collection.find_one({
            '_id': ObjectId(project_id),
            'user_id': user_id
        })
        
        if not project:
            return jsonify({'error': 'Project not found'}), 404

        project_data = {
            'id': str(project['_id']),
            'app_description': project['app_description'],
            'app_type': project.get('app_type', 'react'),
            'files': project.get('generated_files', {}),
            'structure': project.get('structure', {}),
            'status': project.get('status', 'unknown'),
            'created_at': project['created_at'].isoformat(),
            'updated_at': project.get('updated_at', project['created_at']).isoformat(),
            'validation_status': project.get('validation_status', 'unknown')
        }

        return jsonify(project_data)

    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/projects/<project_id>/files/<path:file_path>', methods=['PUT'])
@token_required
def update_project_file(project_id, file_path):
    """Update a specific file in a project"""
    try:
        user_id = str(request.current_user['_id'])
        data = request.get_json()
        
        if not data or 'content' not in data:
            return jsonify({'error': 'File content is required'}), 400

        # Update the file in the database
        result = projects_collection.update_one(
            {
                '_id': ObjectId(project_id),
                'user_id': user_id
            },
            {
                '$set': {
                    f'generated_files.{file_path}': data['content'],
                    'updated_at': datetime.utcnow(),
                    'status': 'modified'
                }
            }
        )

        if result.matched_count == 0:
            return jsonify({'error': 'Project not found'}), 404

        return jsonify({'message': 'File updated successfully'})

    except Exception as e:
        return jsonify({'error': str(e)}), 500

# Non-streaming generation endpoint
@app.route('/generate', methods=['POST'])
@token_required
def generate_code_once():
    try:
        data = request.get_json() or {}
        app_description = data.get('app_description', '')
        app_type = data.get('app_type', 'react')

        if not app_description:
            return jsonify({'error': 'App description is required'}), 400

        current_user = request.current_user
        user_id = str(current_user['_id'])

        # Build improved prompt
        prompt = build_generation_prompt(app_description)

        # Call Anthropic once (non-streaming)
        full_response = None
        for evt in generate_code_with_anthropic_streaming(prompt):
            if evt.get('type') == 'complete':
                full_response = evt.get('content')
                break
            if evt.get('type') == 'error':
                return jsonify({'error': evt.get('content')}), 500

        if not isinstance(full_response, str) or not full_response.strip():
            return jsonify({'error': 'Empty response from model'}), 500

        # Parse generated JSON (with repair fallback)
        parsed_output, parse_error = parse_generated_json(full_response)
        if not parsed_output:
            repaired = repair_generated_json(full_response)
            if repaired:
                parsed_output, parse_error = parse_generated_json(repaired)
                if parsed_output:
                    full_response = repaired
        if not parsed_output:
            # Final fallback: minimal JSON with raw output so UI can display code
            parsed_output = {
                'files': {
                    'RAW_OUTPUT.txt': full_response
                },
                'structure': {
                    'name': 'Generated App (Unparsed)',
                    'description': app_description[:100] + '...' if len(app_description) > 100 else app_description,
                    'main_route': '/',
                    'features': [],
                    'tech_stack': ['React']
                }
            }

        files = parsed_output.get('files', {})
        structure = parsed_output.get('structure', {})

        # Validate files
        is_valid, validation_message = validate_generated_files(files)

        # Enhance structure
        structure = enhance_generated_structure(structure, app_description)

        # Save to database
        project_data = {
            'user_id': user_id,
            'app_description': app_description,
            'app_type': app_type,
            'generated_files': files,
            'structure': structure,
            'created_at': datetime.utcnow(),
            'updated_at': datetime.utcnow(),
            'status': 'generated',
            'file_count': len(files),
            'validation_status': 'valid' if is_valid else 'warning'
        }

        result = projects_collection.insert_one(project_data)
        project_id = str(result.inserted_id)

        # Update user project count
        users_collection.update_one(
            {'_id': ObjectId(user_id)},
            {'$inc': {'projects_count': 1}}
        )

        return jsonify({
            'project_id': project_id,
            'files': files,
            'structure': structure,
            'validation': {
                'status': 'valid' if is_valid else 'warning',
                'message': validation_message
            },
            'stats': {
                'file_count': len(files),
                'total_lines': sum(content.count('\n') + 1 for content in files.values() if isinstance(content, str))
            },
            'message': 'Application generated successfully!'
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500

# Authentication endpoints
@app.route('/auth/google')
def google_login():
    """Redirect to Google OAuth"""
    # Always use the explicit HTTPS redirect uri to avoid scheme downgrade behind proxy
    return google.authorize_redirect(GOOGLE_REDIRECT_URI)

@app.route('/auth/google/callback')
def google_callback():
    """Google OAuth callback"""
    try:
        token = google.authorize_access_token()
        user_info = token.get('userinfo')
        
        if not user_info:
            frontend_base = get_frontend_url()
            return redirect(f"{frontend_base}/?error=oauth_failed")
        
        # Check if user exists
        existing_user = users_collection.find_one({'email': user_info['email']})
        
        if existing_user:
            # Update existing user
            users_collection.update_one(
                {'_id': existing_user['_id']},
                {
                    '$set': {
                        'name': user_info.get('name'),
                        'picture': user_info.get('picture'),
                        'last_login': datetime.utcnow(),
                        'updated_at': datetime.utcnow()
                    }
                }
            )
            user = users_collection.find_one({'_id': existing_user['_id']})
        else:
            # Create new user
            user_data = {
                'google_id': user_info['sub'],
                'email': user_info['email'],
                'name': user_info.get('name', ''),
                'picture': user_info.get('picture', ''),
                'created_at': datetime.utcnow(),
                'updated_at': datetime.utcnow(),
                'last_login': datetime.utcnow(),
                'projects_count': 0,
                'plan': 'free'
            }
            
            result = users_collection.insert_one(user_data)
            user = users_collection.find_one({'_id': result.inserted_id})
        
        # Generate JWT token
        jwt_token = generate_token(user)
        
        # Redirect to frontend with token
        frontend_base = get_frontend_url()
        frontend_url = f"{frontend_base}/auth/callback?token={jwt_token}"
        return redirect(frontend_url)
        
    except Exception as e:
        print(f"OAuth callback error: {e}")
        frontend_base = get_frontend_url()
        return redirect(f"{frontend_base}/?error=oauth_failed")

@app.route('/auth/logout', methods=['POST'])
@token_required
def logout():
    """Logout user"""
    try:
        # In a production app, you might want to blacklist the token
        # For now, we'll just return success and let the client remove the token
        return jsonify({'message': 'Logged out successfully'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/auth/me', methods=['GET'])
@token_required
def get_current_user():
    """Get current user info"""
    try:
        user = request.current_user
        # Remove sensitive information
        user_data = {
            'id': str(user['_id']),
            'email': user['email'],
            'name': user['name'],
            'picture': user.get('picture', ''),
            'plan': user.get('plan', 'free'),
            'projects_count': user.get('projects_count', 0),
            'created_at': user['created_at'].isoformat(),
            'last_login': user['last_login'].isoformat()
        }
        return jsonify(user_data)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/auth/verify-token', methods=['POST'])
def verify_user_token():
    """Verify JWT token"""
    try:
        data = request.get_json()
        token = data.get('token')
        
        if not token:
            return jsonify({'valid': False, 'message': 'Token is required'}), 400
        
        payload = verify_token(token)
        if not payload:
            return jsonify({'valid': False, 'message': 'Token is invalid or expired'}), 401
        
        # Get user from database
        user = users_collection.find_one({'_id': ObjectId(payload['user_id'])})
        if not user:
            return jsonify({'valid': False, 'message': 'User not found'}), 404
        
        user_data = {
            'id': str(user['_id']),
            'email': user['email'],
            'name': user['name'],
            'picture': user.get('picture', ''),
            'plan': user.get('plan', 'free'),
            'projects_count': user.get('projects_count', 0)
        }
        
        return jsonify({'valid': True, 'user': user_data})
        
    except Exception as e:
        return jsonify({'valid': False, 'error': str(e)}), 500


# Health check endpoint
@app.route('/')
def index():
    return jsonify({
        'message': 'Enhanced CodeGen AI Backend',
        'version': '2.0.0',
        'status': 'healthy',
        'features': ['streaming_generation', 'file_validation', 'project_management']
    })

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)