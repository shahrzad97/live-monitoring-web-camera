import os
import cv2
from flask import Flask, render_template, Response, request, jsonify
import time
from werkzeug.utils import secure_filename

app = Flask(__name__)

# Define the path where the video will be saved
video_save_path = os.path.join(os.path.dirname(__file__), "videos")
print("Videos will be saved in:", video_save_path)
if not os.path.exists(video_save_path):
    os.makedirs(video_save_path)

# Initialize the camera
camera = cv2.VideoCapture(0)
if not camera.isOpened():
    raise RuntimeError("Error: Unable to access the camera. Please ensure it's connected and not being used by another application.")

@app.route('/api/getCameras', methods=['GET'])
def getCameras():
   # checks the first 4 indexes.
   index = 0
   arr = []
   i = 1
   while i > 0:
       cap = cv2.VideoCapture(index)
       if cap.read()[0]:
           arr.append(index)
           cap.release()
       index += 1
       i -= 1
   out = {"cameras": arr}
   response = jsonify(out)
   return response

# Set initial exposure settings
default_exposure = -5
camera.set(cv2.CAP_PROP_EXPOSURE, default_exposure)

# Variables to manage recording and ROI
is_recording = False

roi = None  # Define a default None ROI

# Recording and output file handling
out = None
filename = None

# Function to generate frames for streaming
def generate_frames():
    global is_recording, out, filename

    while True:
        success, frame = camera.read()  # Capture the frame from the webcam
        if not success:
            yield (b'--frame\r\nContent-Type: image/jpeg\r\n\r\n' + b'\x00' + b'\r\n\r\n')
            break

        if roi:
            # Draw the selected ROI rectangle on the frame (if defined)
            x, y, w, h = roi
            cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 255, 0), 2)

        if is_recording:
            if out is None:
                # Set up the video writer when starting a new recording
                sanitized_filename = secure_filename(f"video_{int(time.time())}.avi")
                filename = os.path.join(video_save_path, sanitized_filename)
                fourcc = cv2.VideoWriter_fourcc(*'XVID')
                out = cv2.VideoWriter(filename, fourcc, 20.0, (frame.shape[1], frame.shape[0]))

            # Write the frame to the output video file
            out.write(frame)

        # Encode the frame for streaming
        ret, buffer = cv2.imencode('.jpg', frame)
        if not ret:
            continue
        frame = buffer.tobytes()

        # Yield the frame for the video stream
        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n\r\n')

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/video_feed')
def video_feed():
    return Response(generate_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/start_recording', methods=['POST'])
def start_recording():
    global is_recording, is_paused
    is_recording = True
    
    return jsonify({'status': 'Recording started'})

@app.route('/stop_recording', methods=['POST'])
def stop_recording():
    global is_recording, out, filename
    is_recording = False
    
    if out:
        out.release()
        out = None
    return jsonify({'status': f'Recording stopped. Video saved at {filename}' if filename else 'No recording saved'})


@app.route('/set_exposure', methods=['POST'])
def set_exposure():
    try:
        exposure_value = request.form.get('exposure', type=int, default=default_exposure)
        if not (-13 <= exposure_value <= 0):  # Adjust range based on your camera
            return jsonify({'error': 'Exposure value out of range. Must be between -13 and 0.'}), 400
        camera.set(cv2.CAP_PROP_EXPOSURE, exposure_value)
        return jsonify({'status': f'Exposure set to {exposure_value}'})
    except Exception as e:
        return jsonify({'error': f'Failed to set exposure: {str(e)}'}), 500

@app.route('/set_roi', methods=['POST'])
def set_roi():
    global roi
    try:
        x = request.form.get('x', type=int, default=100)
        y = request.form.get('y', type=int, default=100)
        w = request.form.get('w', type=int, default=100)
        h = request.form.get('h', type=int, default=100)

        if w <= 0 or h <= 0:
            return jsonify({'error': 'Width and height must be positive.'}), 400
        if x < 0 or y < 0:
            return jsonify({'error': 'X and Y coordinates must be non-negative.'}), 400

        roi = (x, y, w, h)
        return jsonify({'status': 'ROI set successfully', 'roi': roi})
    except Exception as e:
        return jsonify({'error': f'Failed to set ROI: {str(e)}'}), 500

@app.route('/cleanup', methods=['POST'])
def cleanup():
    global out, camera
    if out:
        out.release()
    if camera.isOpened():
        camera.release()
    return jsonify({'status': 'Resources cleaned up'})

if __name__ == '__main__':
    app.run(debug=False)  # Set debug=False in production
