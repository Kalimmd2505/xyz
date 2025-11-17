document.addEventListener('DOMContentLoaded', function() {
    const mediaInput = document.getElementById('media-upload');
    const previewContainer = document.getElementById('preview-content');

    if (mediaInput && previewContainer) {
        mediaInput.addEventListener('change', function(event) {
            const file = event.target.files[0];

            if (file) {
                const reader = new FileReader();

                reader.onload = function(e) {
                    // Create an <img> element for the preview
                    const img = document.createElement('img');
                    img.src = e.target.result;
                    img.style.maxWidth = '100%';
                    img.style.maxHeight = '100%';
                    img.style.objectFit = 'contain';

                    // Clear any previous content and insert the new image
                    previewContainer.innerHTML = '';
                    previewContainer.appendChild(img);
                };

                // Read the image file as a Data URL
                reader.readAsDataURL(file);
            } else {
                // If no file is selected, revert to placeholder
                previewContainer.innerHTML = '[Image/Reel Placeholder]';
            }
        });
    }
});