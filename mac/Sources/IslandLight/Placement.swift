import AppKit

struct Placement: Equatable {
    let frame: CGRect
    let island: CGRect?
    let radius: CGFloat
    let expansion: CGFloat
    let badgeAnchor: CGPoint
    let beside: Bool

    // The sample uses a top-left origin. AppKit windows use bottom-left.
    init(screen: CGRect, sample: CGRect?, geometry: IslandGeometry?, inset: CGFloat) {
        if let sample {
            let target = geometry.map {
                CGRect(x: sample.minX + $0.bounds.minX, y: screen.maxY - $0.bounds.maxY,
                       width: $0.bounds.width, height: $0.bounds.height)
            }
            // Scale the halo from the compact camera area, including when
            // the very first measurement is already an expanded activity.
            let extent = max((target?.width ?? 0) / 2, target?.height ?? 0)
            expansion = min(1, sqrt(max(0, (extent / inset - 0.8) / 2)))
            radius = geometry?.radius ?? 0
            let edge = target?.minX ?? sample.midX - 2 * inset
            let padding = ceil(12 + 22 * expansion)
            let window = CGRect(x: floor(edge) - 168, y: screen.maxY - sample.height - padding,
                                width: ceil((target?.maxX ?? edge) - floor(edge)) + 168 + padding,
                                height: sample.height + padding)
            frame = window
            island = target?.offsetBy(dx: -window.minX, dy: -window.minY)
            badgeAnchor = CGPoint(x: edge - window.minX - 7 - (8 * expansion).rounded(),
                                   y: (target?.midY ?? screen.maxY - inset / 2) - window.minY)
            beside = true
        } else {
            frame = CGRect(x: screen.midX - 80, y: screen.maxY - 32, width: 160, height: 32)
            island = nil
            radius = 0
            expansion = 0
            badgeAnchor = CGPoint(x: 80, y: 16)
            beside = false
        }
    }
}
