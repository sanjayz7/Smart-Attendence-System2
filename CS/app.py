"""
Main application file for FAMS (Face Attendance Management System)
Initializes Flask app and ties all modules together
"""

import secrets
import logging
from flask import Flask
from config import SECRET_KEY, DEBUG, HOST, PORT, validate_config, get_config_info
from database import close_db
from routes import register_routes

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

def create_app():
    """Create and configure Flask application"""
    app = Flask(__name__)
    
    # Configure app
    app.secret_key = SECRET_KEY
    app.config['DEBUG'] = DEBUG
    
    # Register routes
    register_routes(app)
    
    # Register cleanup on app shutdown
    @app.teardown_appcontext
    def cleanup(error):
        """Cleanup resources on app shutdown"""
        # Don't close DB connection here as it's needed for subsequent requests
        pass
    
    return app

def main():
    """Main application entry point"""
    try:
        # Validate configuration
        config_errors = validate_config()
        if config_errors:
            logger.error("Configuration errors found:")
            for error in config_errors:
                logger.error(f"  - {error}")
            logger.error("Please fix configuration errors before starting the application.")
            return
        
        # Log configuration info
        config_info = get_config_info()
        logger.info("FAMS Configuration:")
        for key, value in config_info.items():
            logger.info(f"  {key}: {value}")
        
        # Create Flask app
        app = create_app()
        
        # Start application
        logger.info(f"Starting FAMS application on {HOST}:{PORT}")
        app.run(
            host=HOST,
            port=PORT,
            debug=DEBUG
        )
        
    except KeyboardInterrupt:
        logger.info("Application stopped by user")
    except Exception as e:
        logger.error(f"Application error: {e}")
        raise
    finally:
        try:
            close_db()
        except Exception as e:
            logger.error(f"Error during cleanup: {e}")
        logger.info("Application shutdown complete")

if __name__ == "__main__":
    main() 