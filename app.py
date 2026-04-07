from flask import Flask, request, send_file, jsonify
from flask_cors import CORS
import os
import tempfile
import subprocess
import uuid
from werkzeug.utils import secure_filename
import logging
import time
import shutil

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
CORS(app)

# Configuration
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024  # 50MB max file size
ALLOWED_EXTENSIONS = {'doc', 'docx'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def convert_doc_to_pdf_libreoffice(input_path, output_dir):
    """Convert DOC/DOCX to PDF using LibreOffice with enhanced font preservation"""
    try:
        logger.info(f"Converting {input_path} to PDF with font preservation...")
        
        # Ensure output directory exists
        os.makedirs(output_dir, exist_ok=True)
        
        # Create a unique temporary profile for this conversion
        profile_dir = f"/tmp/lo_profile_{uuid.uuid4().hex[:8]}"
        os.makedirs(profile_dir, exist_ok=True)
        
        # First, try with advanced PDF export filter for better font preservation
        cmd_advanced = [
            'libreoffice',
            '--headless',
            '--invisible',
            '--nodefault',
            '--nologo',
            '--nolockcheck',
            '--nocrashreport',
            '--norestore',
            '--safe-mode',
            f'-env:UserInstallation=file://{profile_dir}',
            '--convert-to', 'pdf:writer_pdf_Export:{"EmbedStandardFonts":true,"ExportFormFields":false,"FormsType":0,"ExportBookmarks":false,"ExportNotes":false,"SelectPdfVersion":1,"CompressMode":2,"UseTaggedPDF":false,"ExportNotesPages":false}',
            '--outdir', output_dir,
            input_path
        ]
        
        logger.info(f"Trying advanced PDF export with font embedding...")
        
        # Set up environment variables
        env = os.environ.copy()
        env.update({
            'HOME': os.getenv('HOME', '/home/appuser'),
            'DISPLAY': os.getenv('DISPLAY', ':99'),
            'LANG': 'en_US.UTF-8',
            'LC_ALL': 'en_US.UTF-8',
            'TMPDIR': '/tmp',
            'FONTCONFIG_PATH': '/etc/fonts'
        })
        
        # Execute the advanced conversion
        process = subprocess.run(
            cmd_advanced,
            cwd=output_dir,
            env=env,
            capture_output=True,
            text=True,
            timeout=180  # 3 minutes timeout
        )
        
        # If advanced export fails, fall back to simple conversion
        if process.returncode != 0:
            logger.warning("Advanced PDF export failed, trying standard writer_pdf_Export...")
            logger.warning(f"Advanced export error: {process.stderr}")
            
            cmd_standard = [
                'libreoffice',
                '--headless',
                '--invisible',
                '--nodefault',
                '--nologo',
                '--nolockcheck',
                '--nocrashreport',
                '--norestore',
                f'-env:UserInstallation=file://{profile_dir}',
                '--convert-to', 'pdf:writer_pdf_Export',
                '--outdir', output_dir,
                input_path
            ]
            
            logger.info("Running standard PDF export...")
            process = subprocess.run(
                cmd_standard,
                cwd=output_dir,
                env=env,
                capture_output=True,
                text=True,
                timeout=180
            )
            
            # If that also fails, try basic PDF conversion
            if process.returncode != 0:
                logger.warning("Standard PDF export failed, trying basic conversion...")
                logger.warning(f"Standard export error: {process.stderr}")
                
                cmd_basic = [
                    'libreoffice',
                    '--headless',
                    '--invisible',
                    '--nodefault',
                    '--nologo',
                    '--nolockcheck',
                    '--nocrashreport',
                    '--norestore',
                    f'-env:UserInstallation=file://{profile_dir}',
                    '--convert-to', 'pdf',
                    '--outdir', output_dir,
                    input_path
                ]
                
                logger.info("Running basic PDF conversion...")
                process = subprocess.run(
                    cmd_basic,
                    cwd=output_dir,
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=180
                )
        
        # Clean up profile directory
        try:
            shutil.rmtree(profile_dir, ignore_errors=True)
        except Exception as e:
            logger.warning(f"Failed to cleanup profile dir: {e}")
        
        # Check for errors
        if process.returncode != 0:
            logger.error(f"LibreOffice stderr: {process.stderr}")
            logger.error(f"LibreOffice stdout: {process.stdout}")
            raise Exception(f"LibreOffice conversion failed: {process.stderr}")
        
        # Find the generated PDF file
        base_name = os.path.splitext(os.path.basename(input_path))[0]
        expected_pdf = os.path.join(output_dir, f"{base_name}.pdf")
        
        # Look for the PDF file
        if os.path.exists(expected_pdf):
            pdf_path = expected_pdf
        else:
            # Sometimes LibreOffice creates files with different names
            pdf_files = [f for f in os.listdir(output_dir) if f.endswith('.pdf')]
            if pdf_files:
                pdf_path = os.path.join(output_dir, pdf_files[0])
                logger.info(f"Found PDF with different name: {pdf_files[0]}")
            else:
                raise Exception("No PDF file was generated")
        
        # Verify the PDF file
        if not os.path.exists(pdf_path):
            raise Exception("PDF file does not exist after conversion")
        
        file_size = os.path.getsize(pdf_path)
        if file_size == 0:
            raise Exception("Generated PDF file is empty")
        
        logger.info(f"Conversion successful: {pdf_path} (size: {file_size} bytes)")
        return pdf_path
        
    except subprocess.TimeoutExpired:
        logger.error("LibreOffice conversion timed out")
        raise Exception("Conversion timed out (file too large or complex)")
    except Exception as e:
        logger.error(f"Conversion failed: {str(e)}")
        raise Exception(f"Document conversion failed: {str(e)}")

@app.route('/')
def home():
    """Home route for Hugging Face Spaces"""
    return jsonify({
        "message": "DOC to PDF Converter API (LibreOffice - Enhanced Font Preservation)",
        "status": "running",
        "endpoints": {
            "convert": "/convert - POST - Upload DOC/DOCX file for PDF conversion",
            "health": "/health - GET - Health check"
        },
        "usage": {
            "method": "POST",
            "endpoint": "/convert",
            "content_type": "multipart/form-data",
            "field_name": "docFile",
            "supported_formats": ["doc", "docx"],
            "max_file_size": "50MB"
        },
        "features": [
            "Enhanced font style and size preservation",
            "Multiple conversion fallback strategies",
            "Maintains all formatting, fonts, layouts",
            "Handles complex documents with images and tables",
            "Free LibreOffice engine with font embedding"
        ]
    })

@app.route('/health')
def health_check():
    """Health check endpoint"""
    try:
        # Test LibreOffice installation
        env = os.environ.copy()
        env.update({
            'HOME': os.getenv('HOME', '/home/appuser'),
            'DISPLAY': os.getenv('DISPLAY', ':99'),
            'LANG': 'en_US.UTF-8'
        })
        
        result = subprocess.run(
            ['libreoffice', '--version'], 
            capture_output=True, 
            text=True, 
            timeout=15,
            env=env
        )
        
        # Check if Xvfb is running
        xvfb_running = False
        try:
            ps_result = subprocess.run(['ps', 'aux'], capture_output=True, text=True, timeout=5)
            xvfb_running = 'Xvfb :99' in ps_result.stdout
        except:
            pass
            
        # Check font availability
        font_check = False
        try:
            fc_result = subprocess.run(['fc-list'], capture_output=True, text=True, timeout=10)
            font_count = len(fc_result.stdout.splitlines())
            font_check = font_count > 50  # Should have plenty of fonts installed
        except:
            pass
        
        return jsonify({
            "status": "healthy" if result.returncode == 0 else "unhealthy",
            "libreoffice": {
                "status": "available" if result.returncode == 0 else "unavailable",
                "version": result.stdout.strip() if result.returncode == 0 else "unknown",
                "error": result.stderr if result.returncode != 0 else None
            },
            "xvfb_display": {
                "status": "running" if xvfb_running else "not running",
                "display": ":99"
            },
            "fonts": {
                "status": "good" if font_check else "limited",
                "count": font_count if 'font_count' in locals() else 0
            },
            "conversion_method": "LibreOffice headless with enhanced font preservation",
            "user": os.getenv('USER', 'appuser'),
            "home": os.getenv('HOME', '/home/appuser'),
            "current_user_id": os.getuid() if hasattr(os, 'getuid') else 'unknown'
        })
    except Exception as e:
        return jsonify({
            "status": "unhealthy",
            "error": str(e)
        }), 500

@app.route('/convert', methods=['POST'])
def convert_document():
    """Convert DOC/DOCX to PDF with enhanced font preservation"""
    temp_dir = None
    
    try:
        # Check if file is present
        if 'docFile' not in request.files:
            return jsonify({"error": "No file uploaded. Please select a DOC/DOCX file."}), 400
        
        file = request.files['docFile']
        
        if file.filename == '':
            return jsonify({"error": "No file selected."}), 400
        
        if not allowed_file(file.filename):
            return jsonify({"error": "Invalid file type. Please upload a DOC or DOCX file."}), 400
        
        # Create temporary directory
        temp_dir = tempfile.mkdtemp(dir='/tmp')
        logger.info(f"Created temp directory: {temp_dir}")
        
        # Save uploaded file
        filename = secure_filename(file.filename)
        unique_filename = f"{uuid.uuid4()}_{filename}"
        input_file_path = os.path.join(temp_dir, unique_filename)
        
        file.save(input_file_path)
        logger.info(f"Saved file: {input_file_path} (size: {os.path.getsize(input_file_path)} bytes)")
        
        # Convert to PDF using LibreOffice with enhanced font preservation
        logger.info("Starting enhanced LibreOffice conversion...")
        pdf_path = convert_doc_to_pdf_libreoffice(input_file_path, temp_dir)
        
        # Return the PDF file
        return send_file(
            pdf_path,
            as_attachment=True,
            download_name='converted.pdf',
            mimetype='application/pdf'
        )
        
    except Exception as e:
        logger.error(f"Conversion failed: {str(e)}")
        return jsonify({
            "error": "Conversion failed",
            "details": str(e),
            "suggestion": "Try with a simpler document or check if the file is corrupted"
        }), 500
    
    finally:
        # Cleanup
        if temp_dir and os.path.exists(temp_dir):
            try:
                shutil.rmtree(temp_dir)
                logger.info(f"Cleaned up temp directory: {temp_dir}")
            except Exception as cleanup_error:
                logger.error(f"Cleanup error: {cleanup_error}")

@app.errorhandler(413)
def file_too_large(error):
    return jsonify({"error": "File too large. Maximum size is 50MB."}), 413

@app.errorhandler(500)
def internal_error(error):
    return jsonify({"error": "Internal server error"}), 500

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 7860))
    logger.info(f"Starting Flask app on port {port}")
    logger.info(f"Running as user: {os.getenv('USER', 'unknown')}")
    logger.info(f"Home directory: {os.getenv('HOME', 'unknown')}")
    app.run(host='0.0.0.0', port=port, debug=False)
