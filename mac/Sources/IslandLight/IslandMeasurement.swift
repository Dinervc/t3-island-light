import CoreGraphics

struct IslandGeometry: Equatable {
    let bounds: CGRect
    let radius: CGFloat

    func scaled(by factor: CGFloat) -> Self {
        Self(bounds: bounds.applying(CGAffineTransform(scaleX: factor, y: factor)), radius: radius * factor)
    }
}

enum IslandMeasurement {
    // Trace the *outside* of the connected black component under the camera.
    // Following pixel edges costs roughly the perimeter of the shape and skips
    // interior artwork, including the mic glyph, status dot and volume slider.
    static func trace(width: Int, height: Int, anchorY: Int,
                      black: (Int, Int) -> Bool) -> IslandGeometry? {
        let cx = width / 2
        guard width > 0, (0..<height).contains(anchorY), black(cx, anchorY) else { return nil }
        var top = anchorY
        while top > 0 && black(cx, top - 1) { top -= 1 }
        var x = cx, y = top, dx = 1, dy = 0
        var x0 = x, x1 = x, y0 = y, y1 = y
        var minSum = x + y, maxSum = x + y, minDiff = x - y, maxDiff = x - y
        var remaining = 4 * (width + height)
        repeat {
            x += dx
            y += dy
            remaining -= 1
            guard remaining > 0, x > 0, y > 0, x < width, y < height else { return nil }
            x0 = min(x0, x)
            x1 = max(x1, x)
            y0 = min(y0, y)
            y1 = max(y1, y)
            minSum = min(minSum, x + y)
            maxSum = max(maxSum, x + y)
            minDiff = min(minDiff, x - y)
            maxDiff = max(maxDiff, x - y)

            // Keep black on our right at every grid vertex, in top-down coordinates.
            let forwardX = x + min(dx, 0), forwardY = y + min(dy, 0)
            if black(forwardX + min(dy, 0), forwardY - max(dx, 0)) {
                (dx, dy) = (dy, -dx)
            } else if !black(forwardX - max(dy, 0), forwardY + min(dx, 0)) {
                (dx, dy) = (-dy, dx)
            }
        } while x != cx || y != top || dx != 1 || dy != 0

        let w = x1 - x0, h = y1 - y0
        guard w > h, h >= anchorY, y0 < anchorY, abs(x0 + x1 - width) < w / 2 else { return nil }
        // A circular corner cuts (2 - sqrt(2)) * radius off the corner diagonal.
        // Median across four corners tolerates small differences in antialiasing.
        let cuts = [minSum - x0 - y0, x1 + y1 - maxSum, minDiff - x0 + y1, x1 - y0 - maxDiff].sorted()
        guard cuts[1] > 0, cuts[3] - cuts[0] <= max(4, h / 8) else { return nil }
        let estimate = CGFloat(cuts[1] + cuts[2]) / (2 * (2 - sqrt(2.0)))
        let half = CGFloat(h) / 2
        let radius = estimate >= half * 0.85 ? half : estimate
        return IslandGeometry(bounds: CGRect(x: x0, y: y0, width: w, height: h), radius: radius)
    }

    static func measure(_ image: CGImage, anchorY: Int) -> IslandGeometry? {
        // ScreenCaptureKit supplies BGRA. Read the native rows without producing a
        // second color-converted image or retaining any pixels between callbacks.
        guard image.bitsPerPixel == 32, image.bitsPerComponent == 8,
              image.bitmapInfo.contains(.byteOrder32Little),
              image.bytesPerRow >= image.width * 4,
              let data = image.dataProvider?.data, CFDataGetLength(data) >= image.bytesPerRow * image.height,
              let bytes = CFDataGetBytePtr(data) else { return nil }
        let stride = image.bytesPerRow
        func brightness(_ x: Int, _ y: Int) -> UInt8 {
            let p = bytes + y * stride + x * 4
            return max(p[0], p[1], p[2])
        }
        defer { withExtendedLifetime(data) {} }
        guard let shape = trace(width: image.width, height: image.height, anchorY: anchorY,
                                black: { brightness($0, $1) == 0 }) else { return nil }
        // System activities can add a gray outline. Include it only when the
        // same narrow band surrounds the interior on opposing sides.
        let rect = shape.bounds
        func band(x: Int, y: Int, dx: Int, dy: Int) -> Int {
            var length = 0
            while length < max(2, anchorY / 4) {
                let u = x + dx * length, v = y + dy * length
                guard u >= 0, u < image.width, v >= 0, v < image.height,
                      (12...110).contains(brightness(u, v)) else { return length }
                length += 1
            }
            return 0
        }
        let left = band(x: Int(rect.minX) - 1, y: Int(rect.midY), dx: -1, dy: 0)
        let right = band(x: Int(rect.maxX), y: Int(rect.midY), dx: 1, dy: 0)
        let top = band(x: Int(rect.midX), y: Int(rect.minY) - 1, dx: 0, dy: -1)
        let border = CGFloat([left, right, top].sorted()[1])
        return IslandGeometry(bounds: rect.insetBy(dx: -border, dy: -border), radius: shape.radius + border)
    }
}
