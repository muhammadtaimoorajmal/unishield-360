import cv2
import os
import time

def start_collection(camera_source=0, save_interval_seconds=3, output_dir="dataset_images"):
    # Create the output directory if it doesn't exist
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
        print(f"Created directory: {os.path.abspath(output_dir)}")

    print(f"Connecting to camera source: {camera_source}...")
    cap = cv2.VideoCapture(camera_source)

    if not cap.isOpened():
        print("Error: Could not open camera. Please check your camera connection.")
        return

    print(f"Camera connected! Taking a screenshot every {save_interval_seconds} seconds.")
    print(f"Images will be saved to: {os.path.abspath(output_dir)}")
    print("---------------------------------------------------------")
    print("Press 'q' in the video window or Ctrl+C in terminal to stop.")
    print("---------------------------------------------------------")

    last_save_time = time.time()
    image_count = 0

    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                print("Failed to grab frame. Retrying...")
                time.sleep(1)
                continue

            # Show the live feed
            cv2.imshow("Data Collection Feed (Press 'q' to stop)", frame)

            current_time = time.time()
            if current_time - last_save_time >= save_interval_seconds:
                # Save the image
                timestamp = int(current_time)
                filename = os.path.join(output_dir, f"frame_{timestamp}.jpg")
                cv2.imwrite(filename, frame)
                image_count += 1
                print(f"Saved {filename} (Total images collected: {image_count})")
                last_save_time = current_time

            # Press 'q' to quit
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break

    except KeyboardInterrupt:
        print("\nCollection stopped manually.")
    finally:
        cap.release()
        cv2.destroyAllWindows()
        print(f"\nFinished. Total images collected: {image_count}")
        print(f"Next Step: Upload the '{output_dir}' folder to your Google Drive!")

if __name__ == "__main__":
    # You can change camera_source to an IP camera URL (e.g., 'http://192.168.1.100/video') if needed.
    # Set to 0 for the default laptop webcam.
    start_collection(camera_source=0, save_interval_seconds=3)
