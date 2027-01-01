import AppKit

struct Placement: Equatable {
    let frame: CGRect
    let island: CGRect?

    init(screen: CGRect, inset: CGFloat, left: CGRect?, right: CGRect?) {
        // Auxiliary widths are independent of the display's global origin.
        if inset > 0, let left, let right, left.width > 0, right.width > 0,
           screen.width > left.width + right.width {
            let width = screen.width - left.width - right.width
            // Three 9+ groups can be wider than the Dynamic Island.
            let panelWidth = max(160, width + 24)
            let margin = (panelWidth - width) / 2
            frame = CGRect(x: screen.minX + left.width - margin, y: screen.maxY - inset - 28,
                           width: panelWidth, height: inset + 28)
            island = CGRect(x: margin, y: 28, width: width, height: inset)
        } else {
            frame = CGRect(x: screen.midX - 80, y: screen.maxY - inset - 32, width: 160, height: 32)
            island = nil
        }
    }

    @MainActor static func current() -> Placement? {
        let builtIn = NSScreen.screens.first {
            guard let id = $0.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? NSNumber
            else { return false }
            return CGDisplayIsBuiltin(id.uint32Value) != 0
        }
        guard let screen = builtIn ?? NSScreen.screens.first else { return nil }
        return Placement(screen: screen.frame, inset: screen.safeAreaInsets.top,
                         left: screen.auxiliaryTopLeftArea, right: screen.auxiliaryTopRightArea)
    }
}

private extension Kind {
    var color: NSColor {
        let rgb: Int
        switch self {
        case .input: rgb = 0xA4B3FF
        case .failed: rgb = 0xFF6467
        case .done: rgb = 0x00D492
        case .running: rgb = 0x51A2FF
        case .waiting: rgb = 0xA3A3A3
        case .lost: rgb = 0xA1A1A1
        }
        return NSColor(srgbRed: CGFloat(rgb >> 16) / 255, green: CGFloat(rgb >> 8 & 255) / 255,
                       blue: CGFloat(rgb & 255) / 255, alpha: 1)
    }

    // Same eight-point coordinate system as the widget, with AppKit's y-axis up.
    func draw(in context: CGContext, at point: CGPoint, size: CGFloat) {
        context.saveGState()
        defer { context.restoreGState() }
        context.translateBy(x: point.x, y: point.y + size)
        context.scaleBy(x: size / 8, y: -size / 8)
        context.setFillColor(color.cgColor)
        context.setStrokeColor(color.cgColor)
        context.setLineCap(.round)
        context.setLineJoin(.round)
        switch self {
        case .input:
            context.fillEllipse(in: CGRect(x: 0, y: 0, width: 8, height: 8))
        case .failed:
            context.setLineWidth(1.9)
            context.strokeLineSegments(between: [CGPoint(x: 1.5, y: 1.5), CGPoint(x: 6.5, y: 6.5),
                                                 CGPoint(x: 6.5, y: 1.5), CGPoint(x: 1.5, y: 6.5)])
        case .done:
            context.setLineWidth(1.8)
            context.addLines(between: [CGPoint(x: 1.2, y: 4.2), CGPoint(x: 3.3, y: 6.3), CGPoint(x: 6.8, y: 1.9)])
            context.strokePath()
        case .running, .waiting:
            context.setLineWidth(self == .running ? 2.6 / 3 : 2 / 3)
            for i in 0..<8 {
                let angle = CGFloat(i) * .pi / 4
                context.addArc(center: CGPoint(x: 4, y: 4), radius: 10 / 3,
                               startAngle: angle - 0.19, endAngle: angle + 0.19, clockwise: false)
                context.strokePath()
            }
            if self == .waiting {
                context.fillEllipse(in: CGRect(x: 3.15, y: 3.15, width: 1.7, height: 1.7))
            }
        case .lost:
            context.setLineWidth(1.4)
            context.setLineCap(.butt)
            context.setLineDash(phase: 0, lengths: [2, 1.6])
            context.strokeEllipse(in: CGRect(x: 0.7, y: 0.7, width: 6.6, height: 6.6))
        }
    }
}

private final class Badge: NSView {
    let marks: [Mark]
    let size: CGFloat
    let labels: [NSAttributedString]

    init(marks: [Mark], center: CGPoint, contrast: Bool) {
        self.marks = marks
        size = contrast ? 11 : 10
        let font = NSFont.monospacedDigitSystemFont(ofSize: contrast ? 13 : 12, weight: .semibold)
        labels = marks.map { NSAttributedString(string: $0.label,
            attributes: [.font: font, .foregroundColor: NSColor.white]) }
        let width = labels.reduce(CGFloat(marks.count) * (size + 10) + 6) {
            $0 + ($1.length > 0 ? 3 + ceil($1.size().width) : 0)
        }
        super.init(frame: CGRect(x: center.x - width / 2, y: center.y - 9, width: width, height: 18))
        setAccessibilityElement(true)
        setAccessibilityRole(.staticText)
        setAccessibilityLabel(marks.map {
            switch $0.kind {
            case .lost: return "Connection lost"
            case .input: return $0.count == 1 ? "1 chat needs input" : "\($0.count) chats need input"
            default: return "\($0.count) \($0.kind.rawValue)"
            }
        }.joined(separator: ", "))
    }

    required init?(coder: NSCoder) { fatalError() }

    override func draw(_ dirtyRect: NSRect) {
        guard let context = NSGraphicsContext.current?.cgContext else { return }
        NSColor.black.setFill()
        NSBezierPath(roundedRect: bounds, xRadius: 9, yRadius: 9).fill()
        var x: CGFloat = 8
        for (mark, label) in zip(marks, labels) {
            mark.kind.draw(in: context, at: CGPoint(x: x, y: bounds.midY - size / 2), size: size)
            x += size
            if label.length > 0 {
                x += 3
                label.draw(at: CGPoint(x: x, y: bounds.midY - label.size().height / 2))
                x += ceil(label.size().width)
            }
            x += 10
        }
    }
}

final class Overlay: NSPanel {
    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }
    override func constrainFrameRect(_ frameRect: NSRect, to screen: NSScreen?) -> NSRect { frameRect }

    init() {
        super.init(contentRect: .zero, styleMask: [.borderless, .nonactivatingPanel],
                   backing: .buffered, defer: false)
        isOpaque = false
        backgroundColor = .clear
        hasShadow = false
        hidesOnDeactivate = false
        ignoresMouseEvents = true
        level = NSWindow.Level(rawValue: NSWindow.Level.mainMenu.rawValue + 1)
        collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
        animationBehavior = .none
    }

    func show(_ state: Presentation, on placement: Placement) {
        setFrame(placement.frame, display: false)
        let host = NSView(frame: CGRect(origin: .zero, size: placement.frame.size))
        host.wantsLayer = true
        let contrast = NSWorkspace.shared.accessibilityDisplayShouldIncreaseContrast
        let reduced = NSWorkspace.shared.accessibilityDisplayShouldReduceMotion
        let badge = Badge(marks: state.marks,
                          center: CGPoint(x: host.bounds.midX, y: placement.island == nil ? 16 : 12),
                          contrast: contrast)
        host.addSubview(badge)
        contentView = host
        if let kind = state.rim {
            let rim = CAShapeLayer()
            let path = CGMutablePath()
            let double = reduced && kind == .input
            let stroke: CGFloat = contrast ? 2.5 : 1.5
            for offset in double ? [stroke / 2, stroke / 2 + 3.5] : [stroke / 2] {
                let target = placement.island ?? badge.frame
                var pill = target.insetBy(dx: -offset, dy: -offset)
                // Keep the top stroke on screen when the safe area reaches the bezel.
                pill.size.height = min(pill.maxY, host.bounds.maxY - stroke / 2) - pill.minY
                let radius = min(pill.width, pill.height) / 2
                path.addRoundedRect(in: pill, cornerWidth: radius, cornerHeight: radius)
            }
            rim.frame = host.bounds
            rim.path = path
            rim.fillColor = nil
            rim.lineWidth = stroke
            rim.strokeColor = kind.color.cgColor
            rim.contentsScale = backingScaleFactor
            rim.opacity = double || contrast ? 1 : kind == .failed ? 0.5 : 0.6
            if !contrast {
                rim.shadowColor = rim.strokeColor
                rim.shadowRadius = 3
                rim.shadowOpacity = 0.75
                rim.shadowOffset = .zero
            }
            host.layer?.addSublayer(rim)
            if !reduced && !ProcessInfo.processInfo.isLowPowerModeEnabled, let since = state.since {
                animate(rim, kind: kind, elapsed: max(0, -since.timeIntervalSinceNow))
            }
        }
        orderFrontRegardless()
    }

    private func animate(_ layer: CALayer, kind: Kind, elapsed: TimeInterval) {
        let effect = CAKeyframeAnimation(keyPath: "opacity")
        let lifetime: TimeInterval
        switch kind {
        case .input:
            effect.values = [0.4, 1, 0.6, 1, 0.6, 0.6]
            effect.keyTimes = [0, 0.12, 0.24, 0.36, 0.48, 1]
            effect.duration = 2.4
            effect.repeatDuration = 15
            lifetime = 15
        case .failed:
            effect.values = [0, 1, 0.5]
            effect.keyTimes = [0, 0.6, 1]
            lifetime = 0.5
            effect.duration = lifetime
        case .done:
            effect.values = [0, 1, 0.6]
            effect.keyTimes = [0, 0.036, 1]
            lifetime = 1.66
            effect.duration = lifetime
        default: return
        }
        guard elapsed < lifetime else { return }
        effect.beginTime = CACurrentMediaTime() - elapsed
        layer.add(effect, forKey: "attention")
    }
}
