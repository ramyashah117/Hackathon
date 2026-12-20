import cv2


def detect_document_face(image_path):
    # Read the document image
    image = cv2.imread(image_path)

    if image is None:
        print("Error: Image could not be opened.")
        print("Check the image name and path.")
        return

    # Enlarge the document so a small face is easier to detect
    image = cv2.resize(
        image,
        None,
        fx=3,
        fy=3,
        interpolation=cv2.INTER_CUBIC
    )

    # Convert image to grayscale
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    # Improve image contrast
    gray = cv2.equalizeHist(gray)

    # Find OpenCV's built-in face detector file
    cascade_path = (
        cv2.data.haarcascades
        + "haarcascade_frontalface_alt2.xml"
    )

    # Load face detector
    face_detector = cv2.CascadeClassifier(cascade_path)

    if face_detector.empty():
        print("Error: Face detection model could not be loaded.")
        return

    # Detect faces
    faces = face_detector.detectMultiScale(
    gray,
    scaleFactor=1.05,
    minNeighbors=6,
    minSize=(50, 50)
)

    print(f"Faces detected: {len(faces)}")

    if len(faces) == 0:
        print("Result: No face detected in the document.")
        return

    # Select the largest detected face
    largest_face = max(
        faces,
        key=lambda face: face[2] * face[3]
    )

    x, y, width, height = largest_face

    # Add space around the face
    padding = 20

    x1 = max(0, x - padding)
    y1 = max(0, y - padding)

    x2 = min(image.shape[1], x + width + padding)
    y2 = min(image.shape[0], y + height + padding)

    # Crop the detected face
    cropped_face = image[y1:y2, x1:x2]

    # Create a copy for drawing the rectangle
    marked_document = image.copy()

    # Draw a green rectangle around the face
    cv2.rectangle(
        marked_document,
        (x1, y1),
        (x2, y2),
        (0, 255, 0),
        3
    )

    # Add a label above the face
    cv2.putText(
        marked_document,
        "Document Face",
        (x1, max(25, y1 - 10)),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.7,
        (0, 255, 0),
        2
    )

    # Save results
    cv2.imwrite("document_face.jpg", cropped_face)
    cv2.imwrite(
        "face_detected_document.jpg",
        marked_document
    )

    print("Result: Document face detected successfully.")
    print("Saved: document_face.jpg")
    print("Saved: face_detected_document.jpg")
    print("Press any key inside an image window to close.")

    # Display results
    cv2.imshow("Detected Face", cropped_face)

    cv2.imshow(
        "Document with Detected Face",
        marked_document
    )

    cv2.waitKey(0)
    cv2.destroyAllWindows()


image_path = input(
    "Enter the document image path: "
).strip().strip('"')

detect_document_face(image_path)