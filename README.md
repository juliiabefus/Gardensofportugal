# Gardens of Portugal — safe image optimization

This repository is used to prepare optimized WebP copies of images from the Gardens of Portugal WordPress site.

## Safety rules

- Preserve every original image.
- Prepare optimized copies separately; do not overwrite or delete originals.
- Verify each downloaded original and generated WebP file before considering it ready.
- Review visual quality and file size before any upload.
- Do not change WordPress posts, pages, or media references during the preparation stage.
- Uploading replacements and updating published content require a separate, explicit approval.

## Initial test batch

The first batch contains five large media items. The initial workflow will be manual-only (`workflow_dispatch`) and read-only with respect to WordPress. Results should be retained as a downloadable workflow artifact for review.
