"""
Face Recognition Utilities for Attendance System
Handles face encoding, matching, and image processing
"""

import cv2
import numpy as np
# import face_recognition
from PIL import Image, ImageEnhance, ImageFilter
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
import logging
import json
import os
from typing import Optional, List, Tuple, Dict, Any
from io import BytesIO

logger = logging.getLogger(__name__)


class FaceRecognitionError(Exception):
    """Custom exception for face recognition errors"""
    pass


class FaceRecognitionProcessor:
    """Main class for handling face recognition operations"""
    
    def __init__(self, tolerance: float = None, model: str = None):
        self.tolerance = tolerance or getattr(settings, 'FACE_RECOGNITION_TOLERANCE', 0.6)
        self.model = model or getattr(settings, 'FACE_RECOGNITION_MODEL', 'large')
        
    def extract_face_encoding(self, image_path_or_array: any, enhance_image: bool = True) -> Optional[List[float]]:
        import face_recognition
        """
        Extract face encoding from an image file or numpy array
        
        Args:
            image_path_or_array: Path to image file or numpy array
            enhance_image: Whether to enhance image quality before processing
            
        Returns:
            List of face encoding values (128-dimensional) or None if no face found
        """
        try:
            # Load image
            if isinstance(image_path_or_array, str):
                image = face_recognition.load_image_file(image_path_or_array)
            elif isinstance(image_path_or_array, np.ndarray):
                image = image_path_or_array
            else:
                # Handle Django file objects
                image = face_recognition.load_image_file(image_path_or_array)
            
            # Enhance image quality if requested
            if enhance_image:
                image = self._enhance_image_quality(image)
            
            # Detect faces in the image
            face_locations = face_recognition.face_locations(image, model=self.model)
            
            if not face_locations:
                logger.warning("No faces detected in the image")
                return None
            
            if len(face_locations) > 1:
                logger.warning(f"Multiple faces detected ({len(face_locations)}), using the largest one")
                # Use the largest face (by area)
                face_locations = [max(face_locations, key=lambda loc: (loc[2] - loc[0]) * (loc[1] - loc[3]))]
            
            # Generate face encoding
            face_encodings = face_recognition.face_encodings(
                image, 
                face_locations, 
                model=self.model
            )
            
            if face_encodings:
                # Convert numpy array to list for JSON serialization
                encoding = face_encodings[0].tolist()
                logger.info("Face encoding extracted successfully")
                return encoding
            else:
                logger.warning("Could not generate face encoding")
                return None
                
        except Exception as e:
            logger.error(f"Error extracting face encoding: {str(e)}")
            raise FaceRecognitionError(f"Failed to extract face encoding: {str(e)}")
    
    def compare_faces(self, known_encoding: List[float], unknown_encoding: List[float]) -> Tuple[bool, float]:
        import face_recognition
        """
        Compare two face encodings
        
        Args:
            known_encoding: Previously stored face encoding
            unknown_encoding: New face encoding to compare
            
        Returns:
            Tuple of (is_match, confidence_score)
        """
        try:
            if not known_encoding or not unknown_encoding:
                return False, 0.0
            
            # Convert to numpy arrays
            known_np = np.array(known_encoding)
            unknown_np = np.array(unknown_encoding)
            
            # Calculate face distance
            distance = face_recognition.face_distance([known_np], unknown_np)[0]
            
            # Determine if it's a match
            is_match = distance <= self.tolerance
            
            # Calculate confidence score (1.0 - normalized_distance)
            confidence = max(0.0, 1.0 - (distance / self.tolerance))
            
            logger.info(f"Face comparison: distance={distance:.4f}, match={is_match}, confidence={confidence:.4f}")
            
            return is_match, confidence
            
        except Exception as e:
            logger.error(f"Error comparing faces: {str(e)}")
            return False, 0.0
    
    def find_best_match(self, unknown_encoding: List[float], known_encodings: Dict[str, List[float]]) -> Tuple[Optional[str], float]:
        import face_recognition
        """
        Find the best matching face from a collection of known encodings
        
        Args:
            unknown_encoding: Face encoding to match
            known_encodings: Dictionary of {identifier: encoding} pairs
            
        Returns:
            Tuple of (best_match_identifier, confidence_score)
        """
        try:
            if not unknown_encoding or not known_encodings:
                return None, 0.0
            
            best_match = None
            best_confidence = 0.0
            
            unknown_np = np.array(unknown_encoding)
            
            for identifier, known_encoding in known_encodings.items():
                if not known_encoding:
                    continue
                    
                known_np = np.array(known_encoding)
                distance = face_recognition.face_distance([known_np], unknown_np)[0]
                
                # Calculate confidence
                confidence = max(0.0, 1.0 - (distance / self.tolerance))
                
                # Check if this is a match and better than previous best
                if distance <= self.tolerance and confidence > best_confidence:
                    best_match = identifier
                    best_confidence = confidence
            
            logger.info(f"Best match: {best_match} with confidence {best_confidence:.4f}")
            return best_match, best_confidence
            
        except Exception as e:
            logger.error(f"Error finding best match: {str(e)}")
            return None, 0.0
    
    def validate_face_quality(self, image_path_or_array: any) -> Dict[str, Any]:
        import face_recognition
        """
        Validate the quality of a face image for enrollment
        
        Args:
            image_path_or_array: Path to image file or numpy array
            
        Returns:
            Dictionary with quality metrics and recommendations
        """
        try:
            # Load image
            if isinstance(image_path_or_array, str):
                image = cv2.imread(image_path_or_array)
            elif isinstance(image_path_or_array, np.ndarray):
                image = image_path_or_array
            else:
                # Handle Django file objects
                image = cv2.imdecode(np.frombuffer(image_path_or_array.read(), np.uint8), cv2.IMREAD_COLOR)
            
            if image is None:
                raise FaceRecognitionError("Could not load image")
            
            # Convert to RGB for face_recognition
            rgb_image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
            
            # Detect faces
            face_locations = face_recognition.face_locations(rgb_image, model=self.model)
            
            quality_report = {
                'faces_detected': len(face_locations),
                'is_valid': False,
                'quality_score': 0.0,
                'recommendations': [],
                'details': {}
            }
            
            if not face_locations:
                quality_report['recommendations'].append("No face detected. Please ensure face is clearly visible.")
                return quality_report
            
            if len(face_locations) > 1:
                quality_report['recommendations'].append("Multiple faces detected. Please use image with single face.")
                return quality_report
            
            # Analyze single face
            face_location = face_locations[0]
            top, right, bottom, left = face_location
            
            # Calculate face area
            face_width = right - left
            face_height = bottom - top
            face_area = face_width * face_height
            image_area = image.shape[0] * image.shape[1]
            face_ratio = face_area / image_area
            
            # Check image resolution
            min_face_size = 100  # minimum face size in pixels
            face_size_ok = face_width >= min_face_size and face_height >= min_face_size
            
            # Check brightness and contrast
            face_roi = rgb_image[top:bottom, left:right]
            brightness = np.mean(face_roi)
            contrast = np.std(face_roi)
            
            # Check sharpness (using Laplacian variance)
            gray_face = cv2.cvtColor(face_roi, cv2.COLOR_RGB2GRAY)
            sharpness = cv2.Laplacian(gray_face, cv2.CV_64F).var()
            
            # Calculate quality score
            quality_factors = {
                'face_size': min(1.0, face_width * face_height / (150 * 150)),  # normalized to 150x150
                'face_ratio': min(1.0, face_ratio * 10),  # face should be significant portion
                'brightness': 1.0 - abs(brightness - 128) / 128,  # optimal around 128
                'contrast': min(1.0, contrast / 64),  # good contrast
                'sharpness': min(1.0, sharpness / 500)  # sharp enough
            }
            
            quality_score = np.mean(list(quality_factors.values()))
            
            # Generate recommendations
            recommendations = []
            if quality_factors['face_size'] < 0.7:
                recommendations.append("Face is too small. Move closer to camera.")
            if quality_factors['face_ratio'] < 0.3:
                recommendations.append("Face should fill more of the frame.")
            if quality_factors['brightness'] < 0.5:
                recommendations.append("Improve lighting conditions.")
            if quality_factors['contrast'] < 0.5:
                recommendations.append("Increase image contrast.")
            if quality_factors['sharpness'] < 0.5:
                recommendations.append("Image is blurry. Ensure camera is in focus.")
            
            quality_report.update({
                'is_valid': quality_score >= 0.6 and face_size_ok,
                'quality_score': quality_score,
                'recommendations': recommendations,
                'details': {
                    'face_dimensions': {'width': face_width, 'height': face_height},
                    'face_ratio': face_ratio,
                    'brightness': brightness,
                    'contrast': contrast,
                    'sharpness': sharpness,
                    'quality_factors': quality_factors
                }
            })
            
            logger.info(f"Face quality validation: score={quality_score:.3f}, valid={quality_report['is_valid']}")
            return quality_report
            
        except Exception as e:
            logger.error(f"Error validating face quality: {str(e)}")
            return {
                'faces_detected': 0,
                'is_valid': False,
                'quality_score': 0.0,
                'recommendations': [f"Error processing image: {str(e)}"],
                'details': {}
            }
    
    def _enhance_image_quality(self, image: np.ndarray) -> np.ndarray:
        """
        Enhance image quality for better face recognition
        
        Args:
            image: Input image as numpy array
            
        Returns:
            Enhanced image as numpy array
        """
        try:
            # Convert to PIL Image for enhancement
            pil_image = Image.fromarray(image)
            
            # Enhance sharpness
            enhancer = ImageEnhance.Sharpness(pil_image)
            pil_image = enhancer.enhance(1.2)
            
            # Enhance contrast
            enhancer = ImageEnhance.Contrast(pil_image)
            pil_image = enhancer.enhance(1.1)
            
            # Apply slight denoising
            pil_image = pil_image.filter(ImageFilter.MedianFilter(size=3))
            
            # Convert back to numpy array
            enhanced_image = np.array(pil_image)
            
            return enhanced_image
            
        except Exception as e:
            logger.warning(f"Could not enhance image: {str(e)}")
            return image


# Convenience functions for use throughout the application

def extract_face_encoding_from_file(image_file, enhance_image: bool = True) -> Optional[List[float]]:
    """
    Extract face encoding from a Django file object
    
    Args:
        image_file: Django file object (UploadedFile or similar)
        enhance_image: Whether to enhance image quality
        
    Returns:
        Face encoding as list or None if no face found
    """
    processor = FaceRecognitionProcessor()
    return processor.extract_face_encoding(image_file, enhance_image)


def calculate_face_distance(encoding1: List[float], encoding2: List[float]) -> float:
    import face_recognition
    """
    Calculate the distance between two face encodings
    
    Args:
        encoding1: First face encoding
        encoding2: Second face encoding
        
    Returns:
        Distance value (lower = more similar)
    """
    if not encoding1 or not encoding2:
        return float('inf')
    
    try:
        enc1_np = np.array(encoding1)
        enc2_np = np.array(encoding2)
        return face_recognition.face_distance([enc1_np], enc2_np)[0]
    except Exception:
        return float('inf')


def match_face_with_tolerance(known_encoding: List[float], unknown_encoding: List[float], tolerance: float = 0.6) -> Tuple[bool, float]:
    """
    Check if two face encodings match within tolerance
    
    Args:
        known_encoding: Known face encoding
        unknown_encoding: Unknown face encoding to check
        tolerance: Matching tolerance (lower = more strict)
        
    Returns:
        Tuple of (is_match, confidence)
    """
    processor = FaceRecognitionProcessor(tolerance=tolerance)
    return processor.compare_faces(known_encoding, unknown_encoding)


def find_student_match(unknown_encoding: List[float], student_encodings: Dict[str, List[float]], tolerance: float = 0.6) -> Tuple[Optional[str], float]:
    """
    Find matching student from unknown face encoding
    
    Args:
        unknown_encoding: Face encoding to identify
        student_encodings: Dictionary of {student_id: encoding}
        tolerance: Matching tolerance
        
    Returns:
        Tuple of (student_id, confidence) or (None, 0.0) if no match
    """
    processor = FaceRecognitionProcessor(tolerance=tolerance)
    return processor.find_best_match(unknown_encoding, student_encodings)


def validate_enrollment_photo(image_file) -> Dict[str, Any]:
    """
    Validate an image for face enrollment
    
    Args:
        image_file: Django file object
        
    Returns:
        Validation report dictionary
    """
    processor = FaceRecognitionProcessor()
    return processor.validate_face_quality(image_file)


def process_kiosk_image(image_data: bytes, active_encodings: Dict[str, List[float]], tolerance: float = 0.6) -> Dict[str, Any]:
    """
    Process image from kiosk for attendance recognition
    
    Args:
        image_data: Raw image data from kiosk
        active_encodings: Dictionary of active student encodings
        tolerance: Recognition tolerance
        
    Returns:
        Recognition result dictionary
    """
    try:
        # Convert bytes to numpy array
        nparr = np.frombuffer(image_data, np.uint8)
        image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        
        if image is None:
            return {
                'success': False,
                'error': 'Invalid image data',
                'student_id': None,
                'confidence': 0.0
            }
        
        # Convert to RGB
        rgb_image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        
        # Extract face encoding
        processor = FaceRecognitionProcessor(tolerance=tolerance)
        unknown_encoding = processor.extract_face_encoding(rgb_image, enhance_image=True)
        
        if not unknown_encoding:
            return {
                'success': False,
                'error': 'No face detected in image',
                'student_id': None,
                'confidence': 0.0
            }
        
        # Find matching student
        student_id, confidence = processor.find_best_match(unknown_encoding, active_encodings)
        
        if student_id and confidence > 0.6:  # Minimum confidence threshold
            return {
                'success': True,
                'error': None,
                'student_id': student_id,
                'confidence': confidence,
                'encoding': unknown_encoding
            }
        else:
            return {
                'success': False,
                'error': 'No matching student found',
                'student_id': None,
                'confidence': confidence,
                'encoding': unknown_encoding
            }
    
    except Exception as e:
        logger.error(f"Error processing kiosk image: {str(e)}")
        return {
            'success': False,
            'error': f'Processing error: {str(e)}',
            'student_id': None,
            'confidence': 0.0
        }


def create_face_encoding_from_photos(primary_photo, additional_photos: List = None) -> Tuple[Optional[List[float]], float, Dict]:
    """
    Create face encoding from multiple photos for better accuracy
    
    Args:
        primary_photo: Main photo for encoding
        additional_photos: List of additional photos (optional)
        
    Returns:
        Tuple of (encoding, confidence, quality_report)
    """
    processor = FaceRecognitionProcessor()
    
    # Extract encoding from primary photo
    primary_encoding = processor.extract_face_encoding(primary_photo, enhance_image=True)
    
    if not primary_encoding:
        return None, 0.0, {'error': 'No face detected in primary photo'}
    
    # Validate quality
    quality_report = processor.validate_face_quality(primary_photo)
    
    encodings = [primary_encoding]
    
    # Process additional photos if provided
    if additional_photos:
        for photo in additional_photos:
            if photo:
                encoding = processor.extract_face_encoding(photo, enhance_image=True)
                if encoding:
                    # Verify it's the same person
                    is_same, confidence = processor.compare_faces(primary_encoding, encoding)
                    if is_same and confidence > 0.8:
                        encodings.append(encoding)
                    else:
                        quality_report.setdefault('warnings', []).append(
                            f"Additional photo doesn't match primary photo (confidence: {confidence:.2f})"
                        )
    
    # Average the encodings for better accuracy
    if len(encodings) > 1:
        final_encoding = np.mean(encodings, axis=0).tolist()
        confidence = min(1.0, quality_report.get('quality_score', 0.7) + 0.1 * (len(encodings) - 1))
    else:
        final_encoding = primary_encoding
        confidence = quality_report.get('quality_score', 0.7)
    
    quality_report['encodings_used'] = len(encodings)
    
    return final_encoding, confidence, quality_report


def batch_process_encodings(image_files: List, progress_callback=None) -> List[Dict]:
    """
    Process multiple images for face encoding in batch
    
    Args:
        image_files: List of image files to process
        progress_callback: Optional callback function for progress updates
        
    Returns:
        List of processing results
    """
    processor = FaceRecognitionProcessor()
    results = []
    
    for i, image_file in enumerate(image_files):
        try:
            encoding = processor.extract_face_encoding(image_file, enhance_image=True)
            quality = processor.validate_face_quality(image_file)
            
            result = {
                'file': image_file,
                'encoding': encoding,
                'quality': quality,
                'success': encoding is not None and quality['is_valid']
            }
            
            results.append(result)
            
            if progress_callback:
                progress_callback(i + 1, len(image_files), result)
                
        except Exception as e:
            results.append({
                'file': image_file,
                'encoding': None,
                'quality': {'error': str(e)},
                'success': False
            })
    
    return results