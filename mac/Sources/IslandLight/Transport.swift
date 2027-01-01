import Foundation

struct PollSchedule {
    private(set) var revision: Int?
    private var retry: TimeInterval = 0.5

    mutating func success(rev: Int, elapsed: TimeInterval) -> TimeInterval {
        // Some older endpoints ignore "since". Limit unchanged replies even
        // when the endpoint takes a few seconds to answer.
        let interval = rev == revision ? 15.0 : 0.1
        revision = rev
        retry = 0.5
        return max(0, interval - elapsed)
    }

    mutating func failure() -> TimeInterval {
        revision = nil // Recover with an immediate snapshot, even after a server restart.
        defer { retry = min(retry * 2, 30) }
        return retry
    }
}

@MainActor
final class Transport {
    private let session = URLSession(configuration: .ephemeral)
    private var poll: Task<Void, Never>?
    private var watchdog: Task<Void, Never>?

    func stop() {
        poll?.cancel()
        watchdog?.cancel()
        poll = nil
        watchdog = nil
    }

    func start(server: URL, receive: @escaping (Status?) -> Void) {
        guard poll == nil else { return }
        func armWatchdog() {
            watchdog?.cancel()
            watchdog = Task {
                do { try await Task.sleep(for: .seconds(55)) } catch { return }
                receive(nil)
            }
        }
        armWatchdog()
        poll = Task {
            var schedule = PollSchedule()
            while !Task.isCancelled {
                let url: URL
                if let rev = schedule.revision {
                    url = server.appending(path: "t3status.js")
                        .appending(queryItems: [URLQueryItem(name: "since", value: String(rev))])
                } else {
                    url = server.appending(path: "status")
                }
                let request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData,
                                         timeoutInterval: schedule.revision == nil ? 5 : 50)
                let start = ProcessInfo.processInfo.systemUptime
                let delay: TimeInterval
                do {
                    let (data, response) = try await session.data(for: request)
                    guard !Task.isCancelled else { return }
                    guard (response as? HTTPURLResponse)?.statusCode == 200 else {
                        throw URLError(.badServerResponse)
                    }
                    let snapshot = try Status.parse(data)
                    armWatchdog()
                    receive(snapshot)
                    delay = schedule.success(rev: snapshot.rev,
                        elapsed: ProcessInfo.processInfo.systemUptime - start)
                } catch {
                    guard !Task.isCancelled else { return }
                    delay = schedule.failure()
                }
                if delay > 0 { try? await Task.sleep(for: .seconds(delay)) }
            }
        }
    }
}
