import AppKit

struct Settings {
    var server = URL(string: "http://127.0.0.1:8787")!
    var preset = Preset.standard
    var hours: QuietHours?

    init?(_ arguments: [String]) {
        var args = arguments.makeIterator()
        while let option = args.next() {
            guard let value = args.next() else { return nil }
            switch option {
            case "--server":
                guard let url = URL(string: value), ["http", "https"].contains(url.scheme),
                      url.host != nil, url.user == nil, url.password == nil,
                      url.query == nil, url.fragment == nil else { return nil }
                server = url
            case "--preset":
                guard let mode = Preset(rawValue: value) else { return nil }
                preset = mode
            case "--quiet-hours":
                guard let range = QuietHours(value) else { return nil }
                hours = range
            default: return nil
            }
        }
    }
}

@MainActor
final class AppDelegate: NSObject, NSApplicationDelegate {
    private let settings: Settings
    private let transport = Transport()
    private let panel = Overlay()
    private var indicator = Indicator()
    private var shown: Presentation?
    private var placement: Placement?
    private var measurement: Task<Void, Never>?
    private var deadline: Task<Void, Never>?
    private var paused = Set<String>()

    init(settings: Settings) { self.settings = settings }

    func applicationDidFinishLaunching(_ notification: Notification) {
        let workspace = NSWorkspace.shared.notificationCenter
        let distributed = DistributedNotificationCenter.default()
        let center = NotificationCenter.default
        for (source, name) in [
            (workspace, NSWorkspace.screensDidSleepNotification), (workspace, NSWorkspace.screensDidWakeNotification),
            (workspace, NSWorkspace.willSleepNotification), (workspace, NSWorkspace.didWakeNotification),
            (workspace, NSWorkspace.sessionDidResignActiveNotification), (workspace, NSWorkspace.sessionDidBecomeActiveNotification),
            (distributed, Notification.Name("com.apple.screenIsLocked")),
            (distributed, Notification.Name("com.apple.screenIsUnlocked"))
        ] {
            source.addObserver(self, selector: #selector(activity(_:)), name: name, object: nil)
        }
        center.addObserver(self, selector: #selector(displayChanged),
                           name: NSApplication.didChangeScreenParametersNotification, object: nil)
        for name in [Notification.Name.NSSystemTimeZoneDidChange,
                     .NSSystemClockDidChange, .NSProcessInfoPowerStateDidChange] {
            center.addObserver(self, selector: #selector(refresh), name: name, object: nil)
        }
        workspace.addObserver(self, selector: #selector(refresh),
                              name: NSWorkspace.accessibilityDisplayOptionsDidChangeNotification, object: nil)
        if let session = CGSessionCopyCurrentDictionary() as? [String: Any] {
            if session["CGSSessionScreenIsLocked"] as? Bool == true { paused.insert("lock") }
            if session[kCGSessionOnConsoleKey as String] as? Bool == false { paused.insert("session") }
        }
        if CGDisplayIsAsleep(CGMainDisplayID()) != 0 { paused.insert("display") }
        updateActivity()
    }

    @objc private func activity(_ note: Notification) {
        switch note.name {
        case NSWorkspace.screensDidSleepNotification: paused.insert("display")
        case NSWorkspace.screensDidWakeNotification: paused.remove("display")
        case NSWorkspace.willSleepNotification: paused.insert("system")
        case NSWorkspace.didWakeNotification: paused.remove("system")
        case NSWorkspace.sessionDidResignActiveNotification: paused.insert("session")
        case NSWorkspace.sessionDidBecomeActiveNotification: paused.remove("session")
        case Notification.Name("com.apple.screenIsLocked"): paused.insert("lock")
        case Notification.Name("com.apple.screenIsUnlocked"): paused.remove("lock")
        default: return
        }
        updateActivity()
    }

    private func updateActivity() {
        if paused.isEmpty {
            transport.start(server: settings.server) { [weak self] status in
                guard let self else { return }
                if let status { self.indicator.receive(status, at: Date()) }
                else { self.indicator.lost = true }
                self.render()
            }
        } else {
            transport.stop()
            deadline?.cancel()
            hide()
        }
    }

    private func hide() {
        measurement?.cancel()
        measurement = nil
        panel.orderOut(nil)
        panel.contentView = nil
        shown = nil
    }

    @objc private func displayChanged() {
        placement = nil
        hide()
        render()
    }

    @objc private func refresh() {
        shown = nil
        render()
    }

    private func render() {
        guard paused.isEmpty else { return }
        deadline?.cancel()
        let now = Date()
        let state = indicator.display(at: now, preset: settings.preset, quietHours: settings.hours)
        if state != shown {
            if state.marks.isEmpty {
                hide()
            } else if let placement {
                panel.show(state, on: placement)
            } else if measurement == nil {
                measurement = Task { [weak self] in
                    guard let self else { return }
                    let result = await Placement.current()
                    guard !Task.isCancelled else { return }
                    self.measurement = nil
                    self.placement = result
                    if result != nil { self.refresh() }
                }
            }
            shown = state
        }

        let expiry = state.rim == .failed ? state.since?.addingTimeInterval(60) : nil
        let boundary = settings.hours?.nextChange(after: now)
        if let next = [expiry, boundary].compactMap({ $0 }).min() {
            deadline = Task { [weak self] in
                do { try await Task.sleep(for: .seconds(next.timeIntervalSince(now))) } catch { return }
                self?.render()
            }
        }
    }
}

@main
enum IslandLightApp {
    @MainActor static func main() {
        guard let settings = Settings(Array(CommandLine.arguments.dropFirst())) else {
            fputs("Usage: IslandLight [--server URL] [--preset quiet|standard|ambient] [--quiet-hours HH:MM-HH:MM]\n", stderr)
            exit(64)
        }
        let app = NSApplication.shared
        app.setActivationPolicy(.accessory)
        let delegate = AppDelegate(settings: settings)
        app.delegate = delegate
        withExtendedLifetime(delegate) { app.run() }
    }
}
