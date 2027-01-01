import AppKit
import ScreenCaptureKit

@MainActor
final class IslandTracker {
    private var task: Task<Void, Never>?
    private var sleep: Task<Void, Never>?
    private var pointerMonitor: Any?
    private var fallbackTask: Task<Void, Never>?
    private var settleUntil: TimeInterval = 0
    private var now: TimeInterval { ProcessInfo.processInfo.systemUptime }

    func stop() {
        if let pointerMonitor { NSEvent.removeMonitor(pointerMonitor) }
        pointerMonitor = nil
        fallbackTask?.cancel()
        fallbackTask = nil
        task?.cancel()
        sleep?.cancel()
        task = nil
        sleep = nil
    }

    func start(update: @escaping (Placement) -> Void) {
        guard task == nil else { return }
        let builtIn = NSScreen.screens.first {
            guard let id = $0.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? NSNumber
            else { return false }
            return CGDisplayIsBuiltin(id.uint32Value) != 0
        }
        guard let screen = builtIn ?? NSScreen.screens.first else { return }
        let frame = screen.frame
        let inset = screen.safeAreaInsets.top
        guard inset > 0, let left = screen.auxiliaryTopLeftArea, let right = screen.auxiliaryTopRightArea,
              let id = screen.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? NSNumber else {
            update(Placement(screen: frame, sample: nil, geometry: nil, inset: inset))
            return
        }
        let center = frame.midX + (left.width - right.width) / 2
        let sample = CGRect(x: center - 6 * inset, y: 0, width: 12 * inset, height: 4 * inset).integral
        let fallback = Placement(screen: frame, sample: sample, geometry: nil, inset: inset)
        guard #available(macOS 14.2, *), CGPreflightScreenCaptureAccess() else {
            update(fallback)
            return
        }
        let scale = screen.backingScaleFactor
        // A stalled screen capture must never suppress the chat status.
        fallbackTask = Task {
            do { try await Task.sleep(for: .seconds(1)) } catch { return }
            update(fallback)
        }
        task = Task { [self] in
            guard let content = try? await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: false),
                  let display = content.displays.first(where: { $0.displayID == id.uint32Value }) else {
                if !Task.isCancelled {
                    fallbackTask?.cancel()
                    update(fallback)
                }
                return
            }
            guard !Task.isCancelled else { return }
            // Exclude the indicator itself, including another running copy.
            let own = content.applications.filter {
                $0.processID == ProcessInfo.processInfo.processIdentifier || $0.applicationName == "IslandLight"
            }
            let filter = SCContentFilter(display: display, excludingApplications: own, exceptingWindows: [])
            filter.includeMenuBar = true
            let config = SCStreamConfiguration()
            config.sourceRect = sample.offsetBy(dx: -frame.minX, dy: 0)
            config.width = Int(sample.width * scale)
            config.height = Int(sample.height * scale)
            config.showsCursor = false

            // Hit tests on either shoulder detect system activities and HUDs
            // without taking a screenshot on every check.
            let y = frame.maxY - inset / 2
            var outerEdge: CGFloat?
            @MainActor func shoulders() -> [Int] {
                var points = [center - inset, center + inset]
                if let outerEdge { points.append(outerEdge) }
                return points.map {
                    NSWindow.windowNumber(at: CGPoint(x: $0, y: y), belowWindowWithWindowNumber: 0)
                }
            }
            var hits = shoulders()
            var area = CGRect(x: center - inset, y: y - inset / 2, width: inset * 2, height: inset)
            var inside = area.contains(NSEvent.mouseLocation)
            pointerMonitor = NSEvent.addGlobalMonitorForEvents(matching: [.mouseMoved, .leftMouseDragged]) { [weak self] _ in
                guard let self else { return }
                let over = area.contains(NSEvent.mouseLocation)
                if over || inside {
                    let resting = self.now >= self.settleUntil
                    self.settleUntil = self.now + 0.45
                    if resting { self.sleep?.cancel() }
                }
                inside = over
            }

            var last: Placement?
            var nextSample: TimeInterval = 0
            var earliest: TimeInterval = 0
            var misses = 0
            settleUntil = now + 0.3
            while !Task.isCancelled {
                let current = shoulders()
                if hits != current {
                    hits = current
                    settleUntil = now + 0.45
                }
                if now >= earliest && (now >= nextSample || now < settleUntil) {
                    let start = now
                    let image = try? await SCScreenshotManager.captureImage(contentFilter: filter, configuration: config)
                    guard !Task.isCancelled else { return }
                    let geometry = image.flatMap {
                        IslandMeasurement.measure($0, anchorY: Int(inset * scale / 2))?.scaled(by: 1 / scale)
                    }
                    earliest = start + 0.08
                    let expanded = (geometry?.bounds.width ?? 0) > 2 * inset
                    nextSample = now + (geometry == nil ? 2 : expanded ? 1.5 : 10)
                    misses = geometry == nil ? misses + 1 : 0
                    // An intermediate animation frame can have an open contour.
                    if geometry != nil || last == nil || misses >= 5 {
                        let placement = Placement(screen: frame, sample: sample, geometry: geometry, inset: inset)
                        if placement != last {
                            if let island = placement.island {
                                area = island.offsetBy(dx: placement.frame.minX, dy: placement.frame.minY)
                                    .insetBy(dx: -4, dy: -4)
                            }
                            // A live activity may shrink into a privacy dot while
                            // both inner hit tests still point at the island.
                            outerEdge = expanded ? area.maxX - 10 : nil
                            hits = shoulders()
                            if last != nil {
                                settleUntil = max(settleUntil, now + 0.18)
                            }
                            fallbackTask?.cancel()
                            last = placement
                            update(placement)
                        }
                    }
                }
                let delay = now < settleUntil ? max(0.01, earliest - now) : 0.2
                let wait = Task<Void, Never> { try? await Task.sleep(for: .seconds(delay)) }
                sleep = wait
                await wait.value
                guard !Task.isCancelled else { return }
                sleep = nil
            }
        }
    }
}
