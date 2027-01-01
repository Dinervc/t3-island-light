import AppKit
import ScreenCaptureKit

// Pixel coordinates start at the top left. The safe area locates a search
// region only. Its size and aspect ratio do not describe the visible pill.
enum IslandMeasurement {
    static func bounds(width: Int, height: Int, black: (Int, Int) -> Bool) -> CGRect? {
        func run(through center: Int, limit: Int, matches: (Int) -> Bool) -> Range<Int>? {
            guard matches(center) else { return nil }
            var low = center, high = center + 1
            while low > 0 && matches(low - 1) { low -= 1 }
            while high < limit && matches(high) { high += 1 }
            guard low > 0, high < limit else { return nil }
            return low..<high
        }

        guard width > 0, height > 0,
              let rows = run(through: height / 2, limit: height, matches: { black(width / 2, $0) })
        else { return nil }
        let midY = rows.lowerBound + rows.count / 2
        guard let columns = run(through: width / 2, limit: width, matches: { black($0, midY) }),
              columns.count > rows.count, rows.count >= height / 4,
              abs(columns.lowerBound + columns.upperBound - width) <= 2 else { return nil }

        // A black menu bar or a rectangular window is not a measurement.
        // Check the curved ends against the circular cross section at 1/8 height.
        let radius = Double(rows.count) / 2
        let offset = rows.count / 8
        let dy = radius - Double(offset) - 0.5
        let inset = radius - sqrt(radius * radius - dy * dy)
        for y in [rows.lowerBound + offset, rows.upperBound - offset - 1] {
            guard let slice = run(through: width / 2, limit: width, matches: { black($0, y) }),
                  abs(Double(slice.lowerBound - columns.lowerBound) - inset) <= 2,
                  abs(Double(columns.upperBound - slice.upperBound) - inset) <= 2 else { return nil }
        }
        return CGRect(x: columns.lowerBound, y: rows.lowerBound, width: columns.count, height: rows.count)
    }

    @MainActor static func measure(in region: CGRect) async -> CGRect? {
        guard #available(macOS 15.2, *), CGPreflightScreenCaptureAccess() else { return nil }
        // One small in-memory sample per display configuration. No prompt,
        // continuous capture, file output or transmission of the image.
        let image: CGImage? = await withCheckedContinuation { continuation in
            SCScreenshotManager.captureImage(in: region) { image, _ in
                continuation.resume(returning: image)
            }
        }
        guard let image else { return nil }
        let bitmap = NSBitmapImageRep(cgImage: image)
        let pixels = bounds(width: image.width, height: image.height) { x, y in
            guard let color = bitmap.colorAt(x: x, y: y)?.usingColorSpace(.sRGB) else { return false }
            return color.alphaComponent == 1 && max(color.redComponent, color.greenComponent, color.blueComponent) < 0.001
        }
        return pixels?.applying(CGAffineTransform(scaleX: region.width / CGFloat(image.width),
                                                   y: region.height / CGFloat(image.height)))
    }
}

struct Placement: Equatable {
    let frame: CGRect
    let island: CGRect?
    let badgeAnchor: CGPoint
    let beside: Bool

    // The measured rectangle is relative to the top left of the sample.
    // Convert once to AppKit's bottom-left coordinates, including secondary displays.
    init(screen: CGRect, sample: CGRect?, measured: CGRect?) {
        if let sample {
            let target = measured.map {
                CGRect(x: sample.minX + $0.minX, y: screen.maxY - $0.maxY,
                       width: $0.width, height: $0.height)
            }
            // Leave room for three 9+ counts on the app-menu side of the island.
            // With no reliable measurement, stay outside the whole search area.
            let edge = target?.minX ?? sample.minX
            let top = screen.maxY
            let window = CGRect(x: floor(edge) - 150, y: top - sample.height - 10,
                                width: ceil((target?.maxX ?? edge) - floor(edge)) + 160,
                                height: sample.height + 10)
            frame = window
            island = target?.offsetBy(dx: -window.minX, dy: -window.minY)
            badgeAnchor = CGPoint(x: edge - window.minX - 7,
                                   y: (target?.midY ?? top - sample.height / 2) - window.minY)
            beside = true
        } else {
            frame = CGRect(x: screen.midX - 80, y: screen.maxY - 32, width: 160, height: 32)
            island = nil
            badgeAnchor = CGPoint(x: 80, y: 16)
            beside = false
        }
    }

    @MainActor static func current() async -> Placement? {
        let builtIn = NSScreen.screens.first {
            guard let id = $0.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? NSNumber
            else { return false }
            return CGDisplayIsBuiltin(id.uint32Value) != 0
        }
        guard let screen = builtIn ?? NSScreen.screens.first else { return nil }
        let frame = screen.frame
        let inset = screen.safeAreaInsets.top
        guard inset > 0, let left = screen.auxiliaryTopLeftArea, let right = screen.auxiliaryTopRightArea,
              let primary = NSScreen.screens.first else {
            return Placement(screen: frame, sample: nil, measured: nil)
        }
        let center = frame.midX + (left.width - right.width) / 2
        let sample = CGRect(x: center - 2 * inset, y: primary.frame.maxY - frame.maxY,
                            width: 4 * inset, height: ceil(inset * 1.1)).integral
        let measured = await IslandMeasurement.measure(in: sample)
        return Placement(screen: frame, sample: sample, measured: measured)
    }
}
