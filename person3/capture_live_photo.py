import cv2


def capture_live_photo():
    camera = cv2.VideoCapture(0)

    if not camera.isOpened():
        print("Error: Could not open the camera.")
        return

    print("Camera opened successfully.")
    print("Press S to save your photograph.")
    print("Press Q to close without saving.")

    while True:
        success, frame = camera.read()

        if not success:
            print("Error: Could not read camera frame.")
            break

        # Mirror the camera preview
        preview = cv2.flip(frame, 1)

        cv2.putText(
            preview,
            "Press S to capture | Q to quit",
            (20, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (0, 255, 0),
            2
        )

        cv2.imshow("Live Camera", preview)

        key = cv2.waitKey(1) & 0xFF

        if key == ord("s"):
            cv2.imwrite("live_person.jpg", preview)
            print("Photograph saved as live_person.jpg")
            break

        if key == ord("q"):
            print("Camera closed without saving.")
            break

    camera.release()
    cv2.destroyAllWindows()


capture_live_photo()