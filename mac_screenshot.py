"""
MacMate: Intelligent Menu Bar Companion
A macOS menu bar application for taking screenshots and analyzing them with AI.
"""

import rumps
from PIL import ImageGrab
from pathlib import Path
import datetime
import threading
import logging
import re
import os
import subprocess
from typing import Optional, List, Dict, Any
from dataclasses import dataclass
from enum import Enum

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(Path.home() / 'screenshot_app.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


class AppState(Enum):
    """Application states for better state management"""
    IDLE = "Ready"
    PROCESSING = "Processing..."
    SUCCESS = "Done"
    ERROR = "Error"


@dataclass
class AppConfig:
    """Application configuration with validation"""
    save_path: Path
    default_model: str = 'gemma3:4b'
    default_language: str = 'Python'
    max_retries: int = 3
    notification_enabled: bool = True
    
    def __post_init__(self):
        """Validate and setup configuration"""
        try:
            self.save_path.mkdir(parents=True, exist_ok=True)
            logger.info(f"Screenshot directory created/verified: {self.save_path}")
        except Exception as e:
            logger.error(f"Failed to create screenshot directory: {e}")
            raise


class OllamaManager:
    """Manages Ollama API interactions with error handling and retries"""
    
    def __init__(self, max_retries: int = 3):
        self.max_retries = max_retries
        self._ollama = None
        
    @property
    def ollama(self):
        """Lazy import of ollama to handle import errors gracefully"""
        if self._ollama is None:
            try:
                import ollama
                self._ollama = ollama
                logger.info("Ollama module loaded successfully")
            except ImportError as e:
                logger.error(f"Failed to import ollama: {e}")
                raise ImportError(
                    "Ollama package not found. Install with: pip install ollama"
                ) from e
        return self._ollama
    
    def get_available_models(self) -> List[str]:
        """
        Fetch available models from Ollama with error handling
        
        Returns:
            List of model names, or fallback list if fetch fails
        """
        try:
            models_info = self.ollama.list()
            
            # Handle different response formats
            if hasattr(models_info, 'models'):
                models = models_info.models
            else:
                models = models_info.get('models', [])
            
            # Extract model names
            model_names = [
                m['model'] if isinstance(m, dict) else m.model 
                for m in models
            ]
            
            if not model_names:
                logger.warning("No models found, using fallback")
                return ['gemma3:4b']
            
            logger.info(f"Found {len(model_names)} models: {model_names}")
            return model_names
            
        except Exception as e:
            logger.error(f"Error fetching models: {e}", exc_info=True)
            return ['gemma3:4b']  # Fallback
    
    def analyze_image(
        self, 
        model: str, 
        image_path: Path,
        prompt: Optional[str] = None
    ) -> str:
        """
        Analyze image with AI model with retry logic
        
        Args:
            model: Model name to use
            image_path: Path to the image file
            prompt: Optional custom prompt
            
        Returns:
            AI response text
            
        Raises:
            Exception: If analysis fails after all retries
        """
        if not image_path.exists():
            raise FileNotFoundError(f"Image not found: {image_path}")
        
        # Default prompts with fallback
        prompts = [
            prompt if prompt else (
                'You are a precise solver. Look at the image and find the correct answer option. '
                'Return the answer exactly as it appears (e.g. "1. 50" or "A. Paris"). '
                'Do not provide explanations, just the answer.'
            ),
            'Find the answer in this image. Return just the answer text.',
            'What is the answer text?'
        ]
        
        last_error = None
        
        for attempt in range(self.max_retries):
            prompt_idx = min(attempt, len(prompts) - 1)
            current_prompt = prompts[prompt_idx]
            
            try:
                logger.info(f"AI analysis attempt {attempt + 1}/{self.max_retries}")
                logger.debug(f"Using prompt: {current_prompt[:50]}...")
                
                response = self.ollama.chat(
                    model=model,
                    messages=[{
                        'role': 'user',
                        'content': current_prompt,
                        'images': [str(image_path)]
                    }]
                )
                
                raw_answer = response['message']['content'].strip()
                logger.info(f"AI response: {raw_answer}")
                
                return raw_answer
                
            except Exception as e:
                last_error = e
                logger.warning(
                    f"Attempt {attempt + 1} failed: {e}",
                    exc_info=attempt == self.max_retries - 1
                )
                
                if attempt < self.max_retries - 1:
                    # Brief pause before retry
                    import time
                    time.sleep(0.5 * (attempt + 1))
        
        # All retries failed
        error_msg = f"AI analysis failed after {self.max_retries} attempts"
        logger.error(error_msg)
        raise Exception(error_msg) from last_error
    
    @staticmethod
    def extract_answer(raw_response: str) -> str:
        """
        Extract clean answer from AI response
        
        Args:
            raw_response: Raw AI response text
            
        Returns:
            Extracted answer (preferably a number)
        """
        # Return cleaned response
        return raw_response.strip()


class ScreenshotApp(rumps.App):
    """Main application class with optimized error handling"""
    
    def __init__(self, config: Optional[AppConfig] = None):
        """
        Initialize the screenshot app
        
        Args:
            config: Optional configuration object
        """
        super().__init__(AppState.IDLE.value)
        
        # Setup configuration
        if config is None:
            config = AppConfig(
                save_path=Path.home() / "Documents" / "Screenshots"
            )
        self.config = config
        
        # Setup Ollama manager
        self.ollama_manager = OllamaManager(max_retries=config.max_retries)
        
        # Initialize state
        self.selected_model = config.default_model
        self.selected_language = config.default_language
        self._processing_lock = threading.Lock()
        
        # Setup menu
        self._setup_menu()
        
        logger.info("ScreenshotApp initialized successfully")
    
    def _setup_menu(self):
        """Setup the application menu with error handling"""
        try:
            self._setup_language_menu()
            self._setup_model_menu()
            logger.info("Menu setup completed")
        except Exception as e:
            logger.error(f"Menu setup failed: {e}", exc_info=True)
            self.menu.add(rumps.MenuItem("⚠️ Setup Failed", callback=None))
    
    def _setup_model_menu(self):
        """Setup model selection submenu"""
        try:
            # Create submenu
            self.menu.add("Model")
            
            # Fetch available models
            model_names = self.ollama_manager.get_available_models()
            
            # Set default if current selection not available
            if self.selected_model not in model_names and model_names:
                self.selected_model = model_names[0]
                logger.info(f"Default model set to: {self.selected_model}")
            
            # Add model menu items
            for name in model_names:
                item = rumps.MenuItem(name, callback=self._change_model)
                self.menu["Model"].add(item)
                if name == self.selected_model:
                    item.state = True
                    
        except Exception as e:
            logger.error(f"Error setting up model menu: {e}", exc_info=True)
            self.menu.add(rumps.MenuItem("Model Selection Failed", callback=None))

    def _setup_language_menu(self):
        """Setup target language selection submenu"""
        try:
            # Create submenu
            self.menu.add("Target Language")
            
            languages = ['Python', 'Octave', 'JavaScript', 'C++', 'Java']
            
            # Add language menu items
            for lang in languages:
                item = rumps.MenuItem(lang, callback=self._change_language)
                self.menu["Target Language"].add(item)
                if lang == self.selected_language:
                    item.state = True
                    
        except Exception as e:
            logger.error(f"Error setting up language menu: {e}", exc_info=True)
            self.menu.add(rumps.MenuItem("Language Selection Failed", callback=None))

    def _change_language(self, sender):
        """Handle language selection change"""
        try:
            self.selected_language = sender.title
            
            # Update menu checkmarks
            for item in self.menu["Target Language"]:
                self.menu["Target Language"][item].state = (item == sender.title)
            
            self._safe_notify(
                "Language Updated",
                f"Target language set to {self.selected_language}",
                ""
            )
            logger.info(f"Language changed to: {self.selected_language}")
            
        except Exception as e:
            logger.error(f"Error changing language: {e}", exc_info=True)

    
    def _safe_notify(
        self, 
        title: str, 
        subtitle: str, 
        message: str,
        sound: bool = False
    ):
        """
        Send notification with error handling
        
        Args:
            title: Notification title
            subtitle: Notification subtitle
            message: Notification message
            sound: Whether to play sound
        """
        if not self.config.notification_enabled:
            return
        
        try:
            rumps.notification(
                title=title,
                subtitle=subtitle,
                message=message,
                sound=sound
            )
            logger.debug(f"Notification sent: {title} - {subtitle}")
        except Exception as e:
            logger.warning(f"Notification failed (non-fatal): {e}")
    
    def _copy_to_clipboard(self, text: str) -> bool:
        """
        Copy text to system clipboard using pbcopy
        
        Args:
            text: Text to copy
            
        Returns:
            True if successful, False otherwise
        """
        try:
            process = subprocess.Popen(
                'pbcopy', env={'LANG': 'en_US.UTF-8'}, stdin=subprocess.PIPE
            )
            process.communicate(text.encode('utf-8'))
            logger.info("Content copied to clipboard")
            return True
        except Exception as e:
            logger.error(f"Failed to copy to clipboard: {e}")
            return False
    
    def _change_model(self, sender):
        """Handle model selection change"""
        try:
            self.selected_model = sender.title
            
            # Update menu checkmarks
            for item in self.menu["Model"]:
                self.menu["Model"][item].state = (item == sender.title)
            
            self._safe_notify(
                "Model Updated",
                f"Model switched to {self.selected_model}",
                ""
            )
            logger.info(f"Model changed to: {self.selected_model}")
            
        except Exception as e:
            logger.error(f"Error changing model: {e}", exc_info=True)
    
    def _generate_filepath(self, prefix: str = "screenshot") -> Path:
        """
        Generate timestamped filepath for screenshot
        
        Args:
            prefix: Filename prefix
            
        Returns:
            Path object for the new file
        """
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        return self.config.save_path / f"{prefix}_{timestamp}.png"
    
    def _capture_screenshot(self, filepath: Path) -> bool:
        """
        Capture and save screenshot
        
        Args:
            filepath: Path where to save the screenshot
            
        Returns:
            True if successful, False otherwise
        """
        try:
            logger.info(f"Capturing screenshot to: {filepath}")
            screenshot = ImageGrab.grab()
            screenshot.save(filepath)
            logger.info("Screenshot captured successfully")
            return True
            
        except PermissionError as e:
            logger.error("Permission denied - Screen Recording permission needed")
            self._safe_notify(
                "Permission Error",
                "Screen Recording permission required",
                "Grant permission in System Settings > Privacy & Security"
            )
            return False
            
        except Exception as e:
            logger.error(f"Screenshot capture failed: {e}", exc_info=True)
            self._safe_notify(
                "Error",
                "Failed to take screenshot",
                str(e)
            )
            return False
    
    @rumps.clicked("Take Screenshot")
    def capture(self, _):
        """Menu item handler for taking screenshot"""
        filepath = self._generate_filepath()
        
        if self._capture_screenshot(filepath):
            self._safe_notify(
                "Screenshot Saved",
                "Screenshot saved to desktop",
                str(filepath.name)
            )
    
    @rumps.clicked("Analyze with AI")
    def solve_with_ai(self, _):
        """Menu item handler for AI-powered screenshot analysis"""
        # Prevent concurrent processing
        if not self._processing_lock.acquire(blocking=False):
            logger.warning("AI processing already in progress")
            self._safe_notify(
                "Busy",
                "Please wait for current analysis to complete",
                ""
            )
            return
        
        try:
            # Take screenshot
            filepath = self._generate_filepath()
            
            if not self._capture_screenshot(filepath):
                return
            
            # Update UI state
            self.title = AppState.PROCESSING.value
            
            # Process in background thread
            thread = threading.Thread(
                target=self._process_ai,
                args=(filepath,),
                daemon=True
            )
            thread.start()
            
        except Exception as e:
            logger.error(f"Error initiating AI analysis: {e}", exc_info=True)
            self.title = AppState.ERROR.value
            self._safe_notify("Error", "Failed to start AI analysis", str(e))
            self._processing_lock.release()

    @rumps.clicked("Generate Code")
    def generate_code(self, _):
        """Menu item handler for code generation"""
        # Prevent concurrent processing
        if not self._processing_lock.acquire(blocking=False):
            logger.warning("Processing already in progress")
            self._safe_notify(
                "Busy",
                "Please wait for current analysis to complete",
                ""
            )
            return
        
        try:
            # Take screenshot
            filepath = self._generate_filepath()
            
            if not self._capture_screenshot(filepath):
                self._processing_lock.release()
                return
            
            # Update UI state
            self.title = AppState.PROCESSING.value
            
            # Process in background thread
            thread = threading.Thread(
                target=self._process_code_generation,
                args=(filepath,),
                daemon=True
            )
            thread.start()
            
        except Exception as e:
            logger.error(f"Error initiating code analysis: {e}", exc_info=True)
            self.title = AppState.ERROR.value
            self._safe_notify("Error", "Failed to start analysis", str(e))
            self._processing_lock.release()

    def _process_code_generation(self, filepath: Path):
        """
        Process screenshot for code generation in background thread
        """
        try:
            prompt = (
                f"you are a developer who know {self.selected_language} coding and give the full code to get the answer using {self.selected_language}. "
                "dont add any comments or any other instructions. just give the code only"
            )
            
            # Analyze image
            raw_answer = self.ollama_manager.analyze_image(
                model=self.selected_model,
                image_path=filepath,
                prompt=prompt
            )
            
            # Clean up markdown code blocks if present
            clean_code = raw_answer.strip()
            # Regex to extract code between ```language ... ``` or just ``` ... ```
            code_block_match = re.search(r'```(?:[\w\+]+)?\n?(.*?)\n?```', clean_code, re.DOTALL | re.IGNORECASE)
            if code_block_match:
                clean_code = code_block_match.group(1).strip()
            
            # Copy to clipboard
            if self._copy_to_clipboard(clean_code):
                self._safe_notify(
                    "Code Copied",
                    f"{self.selected_language} code copied to clipboard",
                    "Ready to paste"
                )
            else:
                self._safe_notify(
                    "Clipboard Error",
                    "Failed to copy data",
                    "Check logs for details"
                )

            # Reset status to SUCCESS icon
            self.title = AppState.SUCCESS.value
            
            logger.info(f"{self.selected_language} analysis completed and copied")
            
        except Exception as e:
            logger.error(f"Code processing error: {e}", exc_info=True)
            self.title = AppState.ERROR.value
            self._safe_notify(
                "Analysis Error",
                "Failed to generate code",
                str(e)
            )
            
        finally:
            # Cleanup temporary screenshot
            try:
                if filepath.exists():
                    filepath.unlink()
            except Exception as e:
                logger.error(f"Failed to delete screenshot: {e}")

            # Always release the lock
            self._processing_lock.release()
    
    def _process_ai(self, filepath: Path):
        """
        Process screenshot with AI in background thread
        
        Args:
            filepath: Path to the screenshot file
        """
        try:
            # Analyze image
            raw_answer = self.ollama_manager.analyze_image(
                model=self.selected_model,
                image_path=filepath
            )
            
            # Extract clean answer
            answer = OllamaManager.extract_answer(raw_answer)
            
            # Truncate for menu bar if too long
            display_answer = answer
            if len(display_answer) > 20:
                display_answer = display_answer[:20] + "..."
            
            # Update UI with success
            self.title = f"{AppState.SUCCESS.value} {display_answer}"
            
            # success notification
            self._safe_notify(
                "Analysis Completed",
                answer,
                f"Full response: {raw_answer[:100]}{'...' if len(raw_answer) > 100 else ''}"
            )
            
            # Auto-clear status after 10 seconds
            self._auto_clear_status(10)
            
            logger.info(f"AI analysis completed: {answer}")
            
        except FileNotFoundError as e:
            logger.error(f"Screenshot file not found: {e}")
            self.title = AppState.ERROR.value
            self._safe_notify(
                "File Error",
                "Screenshot file not found",
                str(e)
            )
            
        except ImportError as e:
            logger.error(f"Ollama import error: {e}")
            self.title = AppState.ERROR.value
            self._safe_notify(
                "Configuration Error",
                "Ollama not installed",
                "Install with: pip install ollama"
            )
            
        except Exception as e:
            logger.error(f"AI processing error: {e}", exc_info=True)
            self.title = AppState.ERROR.value
            self._safe_notify(
                "AI Error",
                "Failed to process image",
                str(e)
            )
            
        finally:
            # Cleanup temporary screenshot
            try:
                if filepath.exists():
                    filepath.unlink()
                    logger.info(f"Deleted temporary screenshot: {filepath}")
            except Exception as e:
                logger.error(f"Failed to delete screenshot: {e}")

            # Always release the lock
            self._processing_lock.release()
    
    @rumps.clicked("Open Output Folder")
    def open_folder(self, _):
        """Open the screenshots folder in Finder"""
        try:
            os.system(f'open "{self.config.save_path}"')
            logger.info(f"Opened folder: {self.config.save_path}")
        except Exception as e:
            logger.error(f"Failed to open folder: {e}", exc_info=True)
            self._safe_notify(
                "Error",
                "Failed to open folder",
                str(e)
            )
    
    @rumps.clicked("Reset Status")
    def clear_status(self, _):
        """Reset the menu bar title to idle state"""
        self.title = AppState.IDLE.value
        logger.info("Status cleared")

    def _auto_clear_status(self, delay: int = 10):
        """
        Clear status after delay
        
        Args:
            delay: Seconds to wait before clearing
        """
        def clear():
            self.title = AppState.IDLE.value
            logger.info("Status auto-cleared")
        
        timer = threading.Timer(delay, clear)
        timer.start()


def main():
    """Main entry point with error handling"""
    try:
        # Create and run the app
        config = AppConfig(
            save_path=Path.home() / "Documents" / "Screenshots",
            max_retries=3,
            notification_enabled=True
        )
        
        app = ScreenshotApp(config=config)
        app.run()
        
    except KeyboardInterrupt:
        logger.info("Application terminated by user")
        
    except Exception as e:
        logger.critical(f"Fatal error: {e}", exc_info=True)
        raise


if __name__ == "__main__":
    main()