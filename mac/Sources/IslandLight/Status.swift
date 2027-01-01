import Foundation

enum Preset: String { case quiet, standard, ambient }

struct QuietHours {
    let start, end: Int

    init?(_ range: String) {
        func minutes(_ value: Substring) -> Int? {
            let parts = value.split(separator: ":", omittingEmptySubsequences: false)
            guard parts.count == 2, (1...2).contains(parts[0].count), parts[1].count == 2,
                  let h = Int(parts[0]), (0...23).contains(h),
                  let m = Int(parts[1]), (0...59).contains(m) else { return nil }
            return 60 * h + m
        }
        let times = range.split(separator: "-", omittingEmptySubsequences: false)
        guard times.count == 2, let a = minutes(times[0]), let b = minutes(times[1]),
              a != b else { return nil }
        start = a
        end = b
    }

    func contains(_ date: Date, calendar: Calendar = .current) -> Bool {
        let minute = calendar.component(.hour, from: date) * 60 + calendar.component(.minute, from: date)
        return start < end ? (start..<end).contains(minute) : minute >= start || minute < end
    }

    func nextChange(after now: Date, calendar: Calendar = .current) -> Date? {
        let minute = contains(now, calendar: calendar) ? end : start
        // Re-evaluate on a clock jump, even if the boundary itself is skipped.
        let boundary = calendar.nextDate(after: now,
            matching: DateComponents(hour: minute / 60, minute: minute % 60),
            matchingPolicy: .nextTime)
        return [boundary, calendar.timeZone.nextDaylightSavingTimeTransition(after: now)]
            .compactMap { $0 }.min()
    }
}

struct Status: Decodable {
    let running, waiting, failed, done, total, updated, rev, oldestWaiting: Int
    let blocked: Int?
    let thread, environment: String?

    static func parse(_ data: Data) throws -> Status {
        // The held endpoint wraps JSON. Never evaluate server-supplied code.
        let prefix = Data("t3status(".utf8)
        var body = data
        if data.starts(with: prefix), data.suffix(2) == Data(");".utf8) {
            body = data.dropFirst(prefix.count).dropLast(2)
        }
        let value = try JSONDecoder().decode(Status.self, from: body)
        guard [value.running, value.waiting, value.blocked ?? 0, value.failed, value.done,
               value.total, value.updated, value.rev, value.oldestWaiting].allSatisfy({ $0 >= 0 })
        else { throw URLError(.cannotParseResponse) }
        return value
    }

    func sameTarget(as other: Status?) -> Bool {
        thread == other?.thread && environment == other?.environment
    }
}

enum Kind: String { case input, failed, done, running, waiting, lost }

struct Mark: Equatable {
    let kind: Kind
    let count: Int
    var label: String { count > 9 ? "9+" : count > 1 ? String(count) : "" }
}

struct Presentation: Equatable {
    var marks: [Mark] = []
    var rim: Kind?
    var since: Date?
}

// Keep attention clocks independent of the 45-second heartbeat. Only the
// highest-priority chat has an identity in the response.
struct Indicator {
    private var last: Status?
    private var oldest, inputSince, failedSince, doneSince: Date?
    private var visibleFailure: Status?
    var lost = false

    mutating func receive(_ status: Status, at now: Date) {
        lost = status.updated == 0
        let changed = !status.sameTarget(as: last)
        let previous = last?.waiting ?? 0
        let start = now.addingTimeInterval(-Double(status.oldestWaiting))
        if status.waiting == 0 {
            inputSince = nil
            oldest = nil
        } else {
            let hasAge = status.oldestWaiting > 0 || (last?.oldestWaiting ?? 0) > 0
            if previous == 0 || changed || (hasAge && abs(start.timeIntervalSince(oldest ?? start)) > 1.5) {
                oldest = start
                inputSince = start
            }
            if previous > 0 && status.waiting > previous { inputSince = now }
            if status.waiting < previous { inputSince = oldest }
        }
        if status.failed == 0 {
            visibleFailure = nil
            failedSince = nil
        } else if status.waiting == 0 {
            if !status.sameTarget(as: visibleFailure) || status.failed > (visibleFailure?.failed ?? 0) {
                failedSince = now
            }
            visibleFailure = status
        }
        if status.waiting == 0 && status.failed == 0 && status.done > 0 {
            if changed || status.done > (last?.done ?? 0) || doneSince == nil { doneSince = now }
        } else {
            doneSince = nil
        }
        last = status
    }

    func display(at now: Date, preset: Preset, quietHours: QuietHours? = nil) -> Presentation {
        if lost { return Presentation(marks: [Mark(kind: .lost, count: 1)]) }
        guard let s = last else { return Presentation() }
        // The legacy "waiting" field means Needs input. "blocked" means Waiting.
        var marks = [Mark(kind: .input, count: s.waiting), Mark(kind: .failed, count: s.failed)]
        if preset != .quiet && quietHours?.contains(now) != true {
            marks += [Mark(kind: .done, count: s.done), Mark(kind: .running, count: s.running),
                      Mark(kind: .waiting, count: s.blocked ?? 0)]
        }
        var view = Presentation(marks: Array(marks.filter { $0.count > 0 }.prefix(3)))
        switch view.marks.first?.kind {
        case .input: view.rim = .input; view.since = inputSince
        case .failed:
            if let failedSince, now.timeIntervalSince(failedSince) < 60 {
                view.rim = .failed
                view.since = failedSince
            }
        case .done: view.rim = .done; view.since = doneSince
        case .running where preset == .ambient: view.rim = .running
        default: break
        }
        return view
    }
}
