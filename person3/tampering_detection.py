# import cv2
# import os
# from PIL import Image


# def detect_tampering(image_path):
#     compressed_path = "compressed_document.jpg"

#     # Open the original document image
#     original_pil = Image.open(image_path).convert("RGB")

#     # Save it again using a fixed JPEG quality
#     original_pil.save(compressed_path, "JPEG", quality=90)

#     # Read both images using OpenCV
#     original = cv2.imread(image_path)
#     compressed = cv2.imread(compressed_path)

#     if original is None:
#         print("Error: Original image could not be opened.")
#         return

#     if compressed is None:
#         print("Error: Compressed image could not be opened.")
#         return

#     # Ensure both images have the same size
#     compressed = cv2.resize(
#         compressed,
#         (original.shape[1], original.shape[0])
#     )

#     # Find the difference between the images
#     difference = cv2.absdiff(original, compressed)

#     # Amplify the difference so that it becomes visible
#     ela_image = cv2.convertScaleAbs(difference, alpha=15)

#     # Convert ELA result to grayscale
#     gray = cv2.cvtColor(ela_image, cv2.COLOR_BGR2GRAY)

#     # Highlight areas with large differences
#     _, threshold = cv2.threshold(
#         gray,
#         30,
#         255,
#         cv2.THRESH_BINARY
#     )
#     #2nd paste: trying to make it demo-friendly by drawing red boxes around suspicious areas.
#     # Create a copy for drawing suspicious regions
# marked_image = original.copy()

# # Find suspicious regions
# contours, _ = cv2.findContours(
#     threshold,
#     cv2.RETR_EXTERNAL,
#     cv2.CHAIN_APPROX_SIMPLE
# )

# suspicious_regions = 0

# for contour in contours:
#     area = cv2.contourArea(contour)

#     # Ignore very small compression noise
#     if area > 100:
#         x, y, width, height = cv2.boundingRect(contour)

#         cv2.rectangle(
#             marked_image,
#             (x, y),
#             (x + width, y + height),
#             (0, 0, 255),
#             2
#         )

#         suspicious_regions += 1


#     # Calculate the percentage of suspicious pixels
#     suspicious_pixels = cv2.countNonZero(threshold)
#     total_pixels = threshold.shape[0] * threshold.shape[1]
#     suspicious_percentage = (suspicious_pixels / total_pixels) * 100

#     print(f"Suspicious area: {suspicious_percentage:.2f}%")
#     print(f"Suspicious regions found: {suspicious_regions}")

#     if suspicious_percentage > 1:
#         print("Result: Possible tampering detected")
#     else:
#         print("Result: No major tampering detected")

#     # Save the result
#     cv2.imwrite("ela_result.jpg", ela_image)
#     cv2.imwrite("suspicious_regions.jpg", threshold)
#     cv2.imwrite("marked_document.jpg", marked_image)

#     # Display results
#     cv2.imshow("Original Document", original)
#     cv2.imshow("ELA Result", ela_image)
#     cv2.imshow("Suspicious Regions", threshold)
#     cv2.imshow("Marked Document", marked_image)

#     print("Press any key inside an image window to close.")

#     cv2.waitKey(0)
#     cv2.destroyAllWindows()

#     # Remove temporary compressed image
#     if os.path.exists(compressed_path):
#         os.remove(compressed_path)


# image_path = input("Enter the document image path: ").strip().strip('"')
# detect_tampering(image_path)

import cv2
import os
from PIL import Image


def detect_tampering(image_path):
    compressed_path = "compressed_document.jpg"

    # Open and recompress the original image
    original_pil = Image.open(image_path).convert("RGB")
    original_pil.save(compressed_path, "JPEG", quality=90)

    # Read images using OpenCV
    original = cv2.imread(image_path)
    compressed = cv2.imread(compressed_path)

    if original is None:
        print("Error: Original image could not be opened.")
        return

    if compressed is None:
        print("Error: Compressed image could not be opened.")
        return

    # Make both images the same size
    compressed = cv2.resize(
        compressed,
        (original.shape[1], original.shape[0])
    )

    # Perform Error Level Analysis
    difference = cv2.absdiff(original, compressed)
    ela_image = cv2.convertScaleAbs(difference, alpha=15)

    # Convert the result to black and white
    gray = cv2.cvtColor(ela_image, cv2.COLOR_BGR2GRAY)

    _, threshold = cv2.threshold(
        gray,
        30,
        255,
        cv2.THRESH_BINARY
    )

    # Create a copy for drawing red boxes
    marked_image = original.copy()

    # Find suspicious regions
    contours, _ = cv2.findContours(
        threshold,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE
    )

    suspicious_regions = 0

    for contour in contours:
        area = cv2.contourArea(contour)

        # Ignore very small compression noise
        if area > 100:
            x, y, width, height = cv2.boundingRect(contour)

            cv2.rectangle(
                marked_image,
                (x, y),
                (x + width, y + height),
                (0, 0, 255),
                2
            )

            suspicious_regions += 1

    # Calculate suspicious pixel percentage
    suspicious_pixels = cv2.countNonZero(threshold)
    total_pixels = threshold.shape[0] * threshold.shape[1]

    suspicious_percentage = (
        suspicious_pixels / total_pixels
    ) * 100

    print(f"Suspicious area: {suspicious_percentage:.2f}%")
    print(f"Suspicious regions found: {suspicious_regions}")

    if suspicious_percentage > 1:
        print("Result: Possible tampering detected")
    else:
        print("Result: No major tampering detected")

    # Save output images
    cv2.imwrite("ela_result.jpg", ela_image)
    cv2.imwrite("suspicious_regions.jpg", threshold)
    cv2.imwrite("marked_document.jpg", marked_image)

    # Show output images
    cv2.imshow("Original Document", original)
    cv2.imshow("ELA Result", ela_image)
    cv2.imshow("Suspicious Regions", threshold)
    cv2.imshow("Marked Document", marked_image)

    print("Press any key inside an image window to close.")

    cv2.waitKey(0)
    cv2.destroyAllWindows()

    # Delete temporary compressed file
    if os.path.exists(compressed_path):
        os.remove(compressed_path)


image_path = input("Enter the document image path: ").strip().strip('"')
detect_tampering(image_path)