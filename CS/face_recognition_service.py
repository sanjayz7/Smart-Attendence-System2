"""
Face recognition service module for FAMS (Face Attendance Management System)
Handles face detection, training, and recognition operations
"""

import cv2
import numpy as np
import os
import logging
import time
from PIL import Image
from typing import List, Tuple, Optional
from pathlib import Path
from config import (
    TRAINING_IMAGE_DIR, TRAINING_LABEL_DIR,
    FACE_DETECTION_SCALE_FACTOR, FACE_DETECTION_MIN_NEIGHBORS,
    FACE_RECOGNITION_CONFIDENCE_THRESHOLD
)

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class FaceRecognitionService:
    """Handles face recognition operations"""
    
    def __init__(self):
        cascade_path = cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
        self.face_cascade = cv2.CascadeClassifier(cascade_path)
        
        # Check if cascade file loaded successfully
        if self.face_cascade.empty():
            logger.error(f"Failed to load face cascade classifier from {cascade_path}")
            raise Exception("Face detection cascade file not found or invalid")
        else:
            logger.info("Face detection cascade loaded successfully")
        
        self.recognizer = cv2.face.LBPHFaceRecognizer_create()
        self.trainer_path = Path(TRAINING_LABEL_DIR) / "Trainner.yml"
        
        # Load existing model if available
        self._load_model()
    
    def _load_model(self):
        """Load existing trained model if available"""
        try:
            if self.trainer_path.exists():
                self.recognizer.read(str(self.trainer_path))
                logger.info("Loaded existing face recognition model")
            else:
                logger.info("No existing model found, will train new model")
        except Exception as e:
            logger.error(f"Error loading model: {e}")
    
    def detect_faces(self, image: np.ndarray) -> List[Tuple[int, int, int, int]]:
        """Detect faces in an image"""
        try:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            faces = self.face_cascade.detectMultiScale(
                gray,
                scaleFactor=FACE_DETECTION_SCALE_FACTOR,
                minNeighbors=FACE_DETECTION_MIN_NEIGHBORS
            )
            return faces
        except Exception as e:
            logger.error(f"Error detecting faces: {e}")
            return []
    
    def capture_training_images(self, enrollment: str, name: str, 
                              samples: int = 70, camera_index: int = 0) -> dict:
        """Capture training images for a student"""
        try:
            logger.info(f"Starting image capture for {name} (Enrollment: {enrollment})")
            
            # Try different camera indices
            cam = None
            for i in range(3):  # Try indices 0, 1, 2
                try:
                    cam = cv2.VideoCapture(i)
                    if cam.isOpened():
                        camera_index = i
                        # Set camera properties for better performance
                        cam.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                        cam.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                        cam.set(cv2.CAP_PROP_FPS, 30)
                        # Small delay to ensure camera is ready
                        time.sleep(0.5)
                        logger.info(f"Successfully opened camera at index {i} for training")
                        break
                    else:
                        cam.release()
                except Exception as e:
                    logger.warning(f"Failed to open camera at index {i} for training: {e}")
                    if cam:
                        cam.release()
            
            if not cam or not cam.isOpened():
                raise Exception("Cannot open camera. Tried indices 0-2. Please check camera permissions and availability.")
            
            # Create safe name for file naming
            safe_name = self._create_safe_name(name)
            captured_images = []
            sample_count = 0
            start_time = time.time()
            timeout = max(10, samples // 2) + 10
            
            logger.info(f"Capturing {samples} images with timeout: {timeout}s")
            
            while sample_count < samples and (time.time() - start_time) < timeout:
                ret, frame = cam.read()
                if not ret:
                    continue
                
                # Detect faces in frame
                faces = self.detect_faces(frame)
                
                for (x, y, w, h) in faces:
                    # Extract face region
                    face_roi = frame[y:y+h, x:x+w]
                    
                    # Convert to grayscale for training
                    gray_face = cv2.cvtColor(face_roi, cv2.COLOR_BGR2GRAY)
                    
                    # Save image
                    image_path = Path(TRAINING_IMAGE_DIR) / f"{safe_name}.{enrollment}.{sample_count + 1}.jpg"
                    cv2.imwrite(str(image_path), gray_face)
                    
                    captured_images.append(str(image_path))
                    sample_count += 1
                    
                    # Draw rectangle around face
                    cv2.rectangle(frame, (x, y), (x+w, y+h), (0, 255, 0), 2)
                    cv2.putText(frame, f"Sample {sample_count}", (x, y-10), 
                              cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 0), 2)
                    
                    if sample_count >= samples:
                        break
                
                # Display frame
                cv2.imshow('Capture Training Images', frame)
                
                # Break on 'q' key
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    break
            
            # Cleanup
            cam.release()
            cv2.destroyAllWindows()
            
            logger.info(f"Captured {len(captured_images)} images for {name}")
            return {
                "success": True,
                "images_captured": len(captured_images),
                "image_paths": captured_images,
                "student_name": name,
                "enrollment": enrollment
            }
            
        except Exception as e:
            logger.error(f"Error capturing training images: {e}")
            return {
                "success": False,
                "error": str(e),
                "images_captured": 0,
                "image_paths": []
            }
    
    def train_model(self) -> dict:
        """Train the face recognition model"""
        try:
            logger.info("Starting model training...")
            
            # Get training images and labels
            faces, labels = self._get_training_data()
            
            if len(faces) == 0:
                return {
                    "success": False,
                    "error": "No training images found",
                    "faces_count": 0,
                    "labels_count": 0
                }
            
            # Train the recognizer
            self.recognizer.train(faces, np.array(labels))
            
            # Save the trained model
            self.trainer_path.parent.mkdir(parents=True, exist_ok=True)
            self.recognizer.save(str(self.trainer_path))
            
            logger.info(f"Model trained successfully with {len(faces)} faces")
            return {
                "success": True,
                "faces_count": len(faces),
                "labels_count": len(labels),
                "model_path": str(self.trainer_path)
            }
            
        except Exception as e:
            logger.error(f"Error training model: {e}")
            return {
                "success": False,
                "error": str(e),
                "faces_count": 0,
                "labels_count": 0
            }
    
    def _get_training_data(self) -> Tuple[List[np.ndarray], List[int]]:
        """Get training images and their corresponding labels"""
        faces = []
        labels = []
        
        try:
            image_paths = list(Path(TRAINING_IMAGE_DIR).glob("*.jpg"))
            image_paths.extend(Path(TRAINING_IMAGE_DIR).glob("*.jpeg"))
            image_paths.extend(Path(TRAINING_IMAGE_DIR).glob("*.png"))
            
            logger.info(f"Found {len(image_paths)} training images")
            
            for image_path in image_paths:
                try:
                    # Load image
                    pil_image = Image.open(image_path).convert('L')
                    image_np = np.array(pil_image, 'uint8')
                    
                    # Extract enrollment number from filename
                    filename = image_path.stem
                    parts = filename.split('.')
                    
                    if len(parts) < 3:
                        continue
                    
                    enrollment = int(parts[1])
                    
                    # Detect faces in training image
                    detected_faces = self.face_cascade.detectMultiScale(image_np)
                    
                    for (x, y, w, h) in detected_faces:
                        face_roi = image_np[y:y+h, x:x+w]
                        faces.append(face_roi)
                        labels.append(enrollment)
                        
                except Exception as e:
                    logger.warning(f"Error processing {image_path}: {e}")
                    continue
            
            logger.info(f"Processed {len(faces)} faces with {len(set(labels))} unique labels")
            return faces, labels
            
        except Exception as e:
            logger.error(f"Error getting training data: {e}")
            return [], []
    
    def recognize_face(self, face_image: np.ndarray) -> Tuple[Optional[int], float]:
        """Recognize a face and return enrollment number and confidence"""
        try:
            if not self.trainer_path.exists():
                return None, 0.0
            
            # Load model if not already loaded
            if not hasattr(self, '_model_loaded'):
                self.recognizer.read(str(self.trainer_path))
                self._model_loaded = True
            
            # Predict face
            enrollment, confidence = self.recognizer.predict(face_image)
            
            # Lower confidence means better match in LBPH
            # The confidence threshold should be higher (worse match) to be more permissive
            if confidence <= FACE_RECOGNITION_CONFIDENCE_THRESHOLD:
                logger.debug(f"Face recognized with confidence {confidence:.2f} (threshold: {FACE_RECOGNITION_CONFIDENCE_THRESHOLD})")
                return enrollment, confidence
            else:
                logger.debug(f"Face not recognized - confidence {confidence:.2f} exceeds threshold {FACE_RECOGNITION_CONFIDENCE_THRESHOLD}")
                return None, confidence
                
        except Exception as e:
            logger.error(f"Error recognizing face: {e}")
            return None, 0.0
    
    def run_attendance_recognition(self, subject: str, duration: int = 20) -> dict:
        """Run attendance recognition for a specified duration"""
        try:
            logger.info(f"Starting attendance recognition for subject: {subject}, duration: {duration}s")
            
            # Load model
            if not self.trainer_path.exists():
                return {
                    "success": False,
                    "error": "Model not found. Please train the model first.",
                    "attendance_count": 0
                }
            
            # Ensure model is loaded
            try:
                self.recognizer.read(str(self.trainer_path))
                logger.info("Model loaded successfully for attendance recognition")
            except Exception as e:
                logger.error(f"Failed to load model for attendance recognition: {e}")
                return {
                    "success": False,
                    "error": f"Failed to load face recognition model: {e}",
                    "attendance_count": 0
                }
            
            # Check if there are training images
            training_images = list(Path(TRAINING_IMAGE_DIR).glob("*.jpg"))
            if not training_images:
                return {
                    "success": False,
                    "error": "No training images found. Please register students first.",
                    "attendance_count": 0
                }
            logger.info(f"Found {len(training_images)} training images")
            
            # Try different camera indices
            cam = None
            camera_index = 0
            
            for i in range(3):  # Try indices 0, 1, 2
                try:
                    cam = cv2.VideoCapture(i)
                    if cam.isOpened():
                        camera_index = i
                        # Set camera properties for better performance
                        cam.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                        cam.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                        cam.set(cv2.CAP_PROP_FPS, 30)
                        # Small delay to ensure camera is ready
                        time.sleep(0.5)
                        logger.info(f"Successfully opened camera at index {i}")
                        break
                    else:
                        cam.release()
                except Exception as e:
                    logger.warning(f"Failed to open camera at index {i}: {e}")
                    if cam:
                        cam.release()
            
            if not cam or not cam.isOpened():
                return {
                    "success": False,
                    "error": f"Cannot open camera. Tried indices 0-2. Please check camera permissions and availability.",
                    "attendance_count": 0
                }
            
            attendance_records = []
            start_time = time.time()
            frame_count = 0
            
            logger.info(f"Starting attendance recognition loop for {duration} seconds")
            
            while time.time() - start_time < duration:
                ret, frame = cam.read()
                if not ret:
                    logger.warning("Failed to read frame from camera")
                    continue
                
                frame_count += 1
                if frame_count % 30 == 0:  # Log every 30 frames (about 1 second)
                    logger.info(f"Processing frame {frame_count}, time elapsed: {time.time() - start_time:.1f}s")
                
                # Convert to grayscale for face detection
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                
                # Detect faces
                faces = self.detect_faces(frame)
                
                if len(faces) > 0:
                    logger.info(f"Detected {len(faces)} face(s) in frame {frame_count}")
                
                for (x, y, w, h) in faces:
                    # Extract face region
                    face_roi = gray[y:y+h, x:x+w]
                    
                    # Recognize face
                    enrollment, confidence = self.recognize_face(face_roi)
                    
                    if enrollment is not None:
                        logger.info(f"Face recognized: Enrollment {enrollment}, Confidence: {confidence:.2f}")
                    else:
                        logger.info(f"Face not recognized, confidence too low or face not in training data")
                    
                    if enrollment is not None:
                        # Face recognized
                        timestamp = time.time()
                        date = time.strftime('%Y-%m-%d', time.localtime(timestamp))
                        time_str = time.strftime('%H:%M:%S', time.localtime(timestamp))
                        
                        # Check if already recorded for this session
                        if not any(record['enrollment'] == enrollment for record in attendance_records):
                            attendance_records.append({
                                'enrollment': enrollment,
                                'date': date,
                                'time': time_str,
                                'confidence': confidence
                            })
                        
                        # Draw green rectangle for recognized face
                        cv2.rectangle(frame, (x, y), (x+w, y+h), (0, 255, 0), 2)
                        cv2.putText(frame, f"ID: {enrollment}", (x, y-10), 
                                  cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 0), 2)
                    else:
                        # Face not recognized
                        cv2.rectangle(frame, (x, y), (x+w, y+h), (0, 0, 255), 2)
                        cv2.putText(frame, "Unknown", (x, y-10), 
                                  cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 255), 2)
                
                # Display frame
                cv2.imshow('Attendance Recognition', frame)
                
                # Break on 'q' key
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    break
            
            # Cleanup
            cam.release()
            cv2.destroyAllWindows()
            
            logger.info(f"Attendance recognition completed. {len(attendance_records)} students recognized")
            return {
                "success": True,
                "attendance_count": len(attendance_records),
                "attendance_records": attendance_records,
                "subject": subject,
                "duration": duration
            }
            
        except Exception as e:
            logger.error(f"Error running attendance recognition: {e}")
            return {
                "success": False,
                "error": str(e),
                "attendance_count": 0
            }
    
    def _create_safe_name(self, name: str) -> str:
        """Create a safe filename from student name"""
        import re
        safe_name = re.sub(r"[^A-Za-z0-9_\- ]", "", name)
        return "_".join(safe_name.strip().split())
    
    def get_model_info(self) -> dict:
        """Get information about the current model"""
        return {
            "model_path": str(self.trainer_path),
            "model_exists": self.trainer_path.exists(),
            "training_images_dir": str(TRAINING_IMAGE_DIR),
            "training_labels_dir": str(TRAINING_LABEL_DIR)
        }
    
    def test_camera_access(self) -> dict:
        """Test camera access and return status"""
        try:
            logger.info("Testing camera access...")
            
            for i in range(3):  # Try indices 0, 1, 2
                try:
                    cam = cv2.VideoCapture(i)
                    if cam.isOpened():
                        # Try to read a frame
                        ret, frame = cam.read()
                        if ret:
                            height, width = frame.shape[:2]
                            cam.release()
                            logger.info(f"Camera {i} accessible: {width}x{height}")
                            return {
                                "success": True,
                                "camera_index": i,
                                "resolution": f"{width}x{width}",
                                "message": f"Camera {i} is working properly"
                            }
                        else:
                            cam.release()
                            logger.warning(f"Camera {i} opened but cannot read frames")
                    else:
                        logger.warning(f"Camera {i} cannot be opened")
                except Exception as e:
                    logger.warning(f"Error testing camera {i}: {e}")
                    if cam:
                        cam.release()
            
            return {
                "success": False,
                "error": "No cameras accessible. Check permissions and camera availability.",
                "message": "All camera indices (0-2) failed to open or read frames"
            }
            
        except Exception as e:
            logger.error(f"Error testing camera access: {e}")
            return {
                "success": False,
                "error": str(e),
                "message": "Exception occurred while testing cameras"
            }
    
    def get_system_info(self) -> dict:
        """Get system information for debugging"""
        try:
            import cv2
            import numpy as np
            
            info = {
                "opencv_version": cv2.__version__,
                "numpy_version": np.__version__,
                "face_cascade_loaded": not self.face_cascade.empty(),
                "model_exists": self.trainer_path.exists(),
                "training_images_count": len(list(Path(TRAINING_IMAGE_DIR).glob("*.jpg"))),
                "training_labels_count": len(list(Path(TRAINING_LABEL_DIR).glob("*.yml"))),
                "cascade_path": str(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'),
                "confidence_threshold": FACE_RECOGNITION_CONFIDENCE_THRESHOLD
            }
            
            return info
            
        except Exception as e:
            logger.error(f"Error getting system info: {e}")
            return {"error": str(e)}
    
    def cleanup_student_images(self, enrollment: str, name: str) -> dict:
        """Remove all training images for a specific student"""
        try:
            safe_name = self._create_safe_name(name)
            image_pattern = f"{safe_name}.{enrollment}.*.jpg"
            
            # Find and remove images
            image_files = list(Path(TRAINING_IMAGE_DIR).glob(image_pattern))
            
            removed_count = 0
            for image_file in image_files:
                try:
                    image_file.unlink()
                    removed_count += 1
                    logger.info(f"Removed image: {image_file}")
                except Exception as e:
                    logger.error(f"Error removing image {image_file}: {e}")
            
            # Retrain model if images were removed
            if removed_count > 0:
                logger.info("Retraining model after image removal...")
                train_result = self.train_model()
                if train_result["success"]:
                    logger.info("Model retrained successfully")
                else:
                    logger.warning("Model retraining failed")
            
            return {
                "success": True,
                "images_removed": removed_count,
                "model_retrained": removed_count > 0
            }
            
        except Exception as e:
            logger.error(f"Error cleaning up student images: {e}")
            return {
                "success": False,
                "error": str(e),
                "images_removed": 0
            }

# Global face recognition service instance
face_service = FaceRecognitionService()

# Backward compatibility functions
def getImagesAndLabels(path, detector):
    """Get training images and labels (for backward compatibility)"""
    return face_service._get_training_data()

def capture_images(enrollment, name, samples, email=None):
    """Capture training images (for backward compatibility)"""
    result = face_service.capture_training_images(enrollment, name, samples)
    return result

def run_attendance(subject, duration):
    """Run attendance recognition (for backward compatibility)"""
    result = face_service.run_attendance_recognition(subject, duration)
    return result 