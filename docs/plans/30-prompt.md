# Prompt of plan 30

With an example image made by Gemini Nano Banana 3 from `examples/SM9_EN_53.png` (local only: `examples/lineart-gemini-SM9_EN_53.png`):

> a new webapp idea like bleed that works on exact cards.
>
> I would like a tool that takes an pokemon (or other TCG) card image as input, does some processing and outputs a kind of black-white line-art image. A bit like edge detection, colour Canny, the foreground layer step (picker web app), some posterization (flat like some manga/anime drawing). Each step should be parameterizable but choose good defaults. (Maybe also do a bit of research for inspirations of how this could be done and how it could look like.)
>
> The goal would be to have an image (or even vector graphic) that can be used to print and then colour myself. Something like a Mandala, Colour by numbers.
>
> What I think would be good to also include in the analysis, processing (without order):
>
> - subject detection in the art frame, so what is the pokemon/item/trainer vs. what is background
> - subject detection also for cameo pokemon, so not the primary one but also other additional ones (may also be trainers)
> - some colour flattening (posterization) to simplify features, maybe similar to UI skeletons, to see the main features and layout in the image
> - detection of the art window: to distinguish between half-art and full-art cards; maybe also the detection if the art extends out of the window (e.g., `examples/2M6P_Classic_EN_12-2x.png`)
>
> Example where the art almost looks like a posterized form (even if still a bit busy): `examples/2M6P_Classic_EN_6-2x.png`, `examples/2M6P_Classic_EN_21-2x.png`, `examples/SM8_EN_206.png`
>
> A nice feature for the UI would be something like the layer slides to adjust the effects. I'm unsure if it is computational feasible to adjust the effects on the fly (like in an offline mode).
>
> The UI style should otherwise be like the picker/bleed webapps.
>
> Work on a separate git worktree.

The prompt also contained Nano Banana's own hints on the techniques, in short:

1. Simplify: bilateral filter or mean shift, k-means colour quantization, segmentation of the subjects (SAM, Mask R-CNN, U-Net).
2. Lines: Canny or Sobel, learned edges (HED, BDCN), line drawing models (Informative Drawings, SketchKeras, APDrawingGAN).
3. Polish: thinning (Guo-Hall, Zhang-Suen) and dilation for an even line width, Douglas–Peucker and Bézier fitting (Potrace), a planar map of closed areas without loose ends.
4. Further: Pix2Pix, ControlNet, sketch simplification (Simo-Serra et al.), colour by number from watershed areas.

Answers to the planning questions:

- Engine: Python only (Pyodide).
- Models: "Small ones, the large ones likely only for the Python CLI. Or if we can quantize them enough and add them to our static assets to not be too large."
- Default content: art only.
- Outputs besides PNG: SVG and colour by numbers.

Comments on the plan:

- "You can also make a module `lineart`, it doesn't need to be flat."
- On the OpenCV modules missing in the browser build: "I'm unsure if this is a limit or if we can or want to build it ourselves?"
- "Some update, plan29 was already merged, so we can work directly in the working directory and start from `main`."
