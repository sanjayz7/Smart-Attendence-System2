# Student Removal Feature

## Overview
This feature allows administrators to completely remove students and their data from the Face Attendance Management System (FAMS) when they leave the college.

## What Gets Removed
When a student is removed, the following data is permanently deleted:

1. **Training Photos**: All facial recognition training images for the student
2. **Student Record**: Student's basic information from the database
3. **Attendance Records**: All automatic and manual attendance records
4. **Model Retraining**: The face recognition model is automatically retrained

## How to Use

### Access
1. Login to the admin panel (username: `admin`, password: `admin123`)
2. Navigate to the "Students" tab
3. Each student row will have a "Remove" button

### Removal Process
1. Click the "Remove" button for the student you want to remove
2. A confirmation modal will appear showing:
   - Student name and enrollment number
   - Number of photos that will be deleted
   - Warning about permanent deletion
3. Review the information carefully
4. Click "Yes, Remove Student" to proceed or "Cancel" to abort

### Safety Features
- **Confirmation Modal**: Prevents accidental deletions
- **Photo Count Display**: Shows exactly how many photos will be deleted
- **Detailed Warnings**: Clear explanation of what will happen
- **Logging**: All actions are logged for audit purposes

## Technical Details

### Files Modified
- `flask_fams.py`: Added removal logic and route
- `admin_dashboard.html`: Added remove buttons and confirmation modal

### New Functions
- `remove_student_data()`: Core removal logic
- `/remove_student` route: Handles removal requests

### Database Operations
- Removes from `students` collection
- Removes from `attendance` collection  
- Removes from `manual_attendance` collection

### File System Operations
- Deletes training images using pattern matching
- Automatically retrains the face recognition model

## Important Notes

⚠️ **WARNING**: This action is **PERMANENT** and **CANNOT BE UNDONE**

- All student data will be permanently deleted
- Training photos will be removed from the system
- The face recognition model will be retrained
- No backup is created automatically

## Recommendations

1. **Backup First**: Consider backing up the database before bulk removals
2. **Verify Enrollment**: Double-check the enrollment number before removal
3. **Batch Operations**: For multiple students, remove them one by one to ensure accuracy
4. **Audit Trail**: Check the console logs for detailed removal information

## Troubleshooting

### Common Issues
- **Student Not Found**: Verify the enrollment number exists
- **Permission Errors**: Ensure the application has write access to the TrainingImage directory
- **Model Training Failures**: Check if OpenCV and face recognition libraries are properly installed

### Logs
All removal operations are logged to the console with detailed information about:
- Files deleted
- Database records removed
- Model retraining status
- Any errors encountered 