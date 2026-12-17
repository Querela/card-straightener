/plan I want a script that takes an image from pokemon cards as input and extracts the image.

The main points are that pokemon cards in the image might be distorted, tilted, rotated and need to be adjusted so the perspective is like a plain flat scan of the card and not a picture taken which is never straight. The extracted card image might have an optional configurable X pixel margin. If requested it should make the background and rounded corners transparent.

I also want to have a warning if the extracted card image is not quite in the standard pokemon card format (width/height ratio).

It would also be nice to have an extra script that can then extract the card title from the image to build up metadata. (optional)

It should be able to run on device, use opencv or similar. Might even use machine learning/language models if on still device.
Use models should be scoped to the project folder, so relative paths, e.g., in `.models/`.
Use `uv` with inline dependency metadata.

Document everything concisely. Structure the code and add comments.

I put some input images into #attachment:examples . With source information in #attachment:links.jsonl .

It would also good to have a script that takes a link and finds images, currently primarily focused on ebay product images.
