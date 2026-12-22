# Plan 13: opencv.js whitelist for the detection (build_js.py --config).
#
# Only what card_straightener's detection calls (signals, candidates, refine, warp), plus the
# LineSegmentDetector class, which the official build names but does not bind (no LSD there).
# Geometry functions (contourArea, convexHull, ...) live in the `geometry` module in OpenCV 5
# but are listed by name like the imgproc ones.

core = {
    '': ['kmeans', 'setRNGSeed', 'countNonZero', 'mean', 'minMaxLoc', 'split', 'merge', 'magnitude', 'copyMakeBorder'],
    'Algorithm': [],
}

imgproc = {
    '': [
        'approxPolyDP', 'arcLength', 'boxPoints', 'Canny', 'contourArea', 'convexHull', 'createLineSegmentDetector',
        'cvtColor', 'dilate', 'distanceTransform', 'drawContours', 'erode', 'fillConvexPoly', 'fillPoly', 'findContours',
        'GaussianBlur', 'getPerspectiveTransform', 'getStructuringElement', 'grabCut', 'intersectConvexConvex',
        'Laplacian', 'minAreaRect', 'morphologyEx', 'pointPolygonTest', 'remap', 'resize', 'Scharr', 'Sobel',
        'threshold', 'warpPerspective', 'boxFilter', 'connectedComponentsWithStats',
    ],
    'LineSegmentDetector': ['detect'],
}

white_list = makeWhiteList([core, imgproc])  # noqa: F821  (defined by the generator)
