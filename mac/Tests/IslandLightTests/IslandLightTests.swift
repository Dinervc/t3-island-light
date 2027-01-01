import XCTest
@testable import IslandLight

final class IslandLightTests: XCTestCase {
    private let now = Date(timeIntervalSince1970: 86400)
    private let json = #"{"running":2,"waiting":3,"blocked":4,"failed":1,"done":12,"total":22,"updated":1,"rev":0,"oldestWaiting":8,"thread":"a","environment":"e"}"#

    private func snapshot(running: Int = 0, input: Int = 0, failed: Int = 0, done: Int = 0,
                          waiting: Int = 0, age: Int = 0, thread: String = "a") -> Status {
        Status(running: running, waiting: input, failed: failed, done: done, total: 22,
               updated: 1, rev: 1, oldestWaiting: age, blocked: waiting, thread: thread, environment: "e")
    }

    func testWireFormat() throws {
        let value = try Status.parse(Data("t3status(\(json));".utf8))
        XCTAssertEqual(value.blocked, 4)
        XCTAssertEqual(value.thread, "a")
        XCTAssertEqual(value.environment, "e")
        XCTAssertEqual(value.total, 22)
        XCTAssertEqual(value.rev, 0)
        let legacy = json.replacingOccurrences(of: #""blocked":4,"#, with: "")
        XCTAssertNil(try Status.parse(Data(legacy.utf8)).blocked)
        for bad in ["{}", "t3status(\(json));other()", "code();t3status(\(json));",
                    json.replacingOccurrences(of: ":4", with: ":-1"),
                    json.replacingOccurrences(of: ":4", with: ":false")] {
            XCTAssertThrowsError(try Status.parse(Data(bad.utf8)))
        }
    }

    func testPriorityAndPresets() throws {
        var model = Indicator()
        XCTAssertEqual(model.display(at: now, preset: .standard), Presentation())
        model.receive(try Status.parse(Data(json.utf8)), at: now)
        let view = model.display(at: now, preset: .ambient)
        XCTAssertEqual(view.marks.map(\.kind), [.input, .failed, .done])
        XCTAssertEqual(view.marks.map(\.label), ["3", "", "9+"])
        XCTAssertEqual(view.rim, .input)
        XCTAssertEqual(view.since, now.addingTimeInterval(-8))
        XCTAssertEqual(model.display(at: now, preset: .quiet).marks.map(\.kind), [.input, .failed])
        model.receive(snapshot(running: 2, done: 1, waiting: 3), at: now)
        XCTAssertEqual(model.display(at: now, preset: .ambient).rim, .done)
        model.receive(snapshot(running: 2, waiting: 3), at: now)
        XCTAssertEqual(model.display(at: now, preset: .standard).marks.map(\.kind), [.running, .waiting])
        XCTAssertNil(model.display(at: now, preset: .standard).rim)
        XCTAssertEqual(model.display(at: now, preset: .ambient).rim, .running)
        XCTAssertTrue(model.display(at: now, preset: .quiet).marks.isEmpty)
        model.receive(snapshot(waiting: 3), at: now)
        XCTAssertNil(model.display(at: now, preset: .ambient).rim)
        model.receive(snapshot(), at: now)
        XCTAssertEqual(model.display(at: now, preset: .standard), Presentation())
    }

    func testConnectionLossAndRecovery() throws {
        var model = Indicator()
        let stale = json.replacingOccurrences(of: #""updated":1"#, with: #""updated":0"#)
        model.receive(try Status.parse(Data(stale.utf8)), at: now)
        XCTAssertEqual(model.display(at: now, preset: .quiet).marks.map(\.kind), [.lost])
        model.receive(snapshot(done: 1), at: now)
        XCTAssertEqual(model.display(at: now, preset: .standard).rim, .done)
        model.lost = true
        XCTAssertNil(model.display(at: now, preset: .ambient).rim)
    }

    func testInputClockIgnoresHeartbeatsAndRestartsForANewRequest() {
        var model = Indicator()
        model.receive(snapshot(input: 1, age: 20), at: now)
        let start = now.addingTimeInterval(-20)
        XCTAssertEqual(model.display(at: now, preset: .standard).since, start)
        let later = now.addingTimeInterval(45)
        model.receive(snapshot(input: 1, age: 64), at: later)
        XCTAssertEqual(model.display(at: later, preset: .standard).since, start)
        model.receive(snapshot(input: 2, age: 65), at: later)
        XCTAssertEqual(model.display(at: later, preset: .standard).since, later)
        model.receive(snapshot(input: 1, age: 65), at: later)
        XCTAssertEqual(model.display(at: later, preset: .standard).since, start)
    }

    func testFailureKeepsPriorityAfterRimExpires() {
        var model = Indicator()
        let failed = snapshot(failed: 1, done: 3)
        model.receive(failed, at: now)
        model.receive(snapshot(input: 1, failed: 1, thread: "b"), at: now.addingTimeInterval(10))
        model.receive(failed, at: now.addingTimeInterval(45))
        XCTAssertEqual(model.display(at: now.addingTimeInterval(59), preset: .standard).rim, .failed)
        let later = now.addingTimeInterval(60)
        XCTAssertNil(model.display(at: later, preset: .standard).rim)
        XCTAssertEqual(model.display(at: later, preset: .standard).marks.first?.kind, .failed)
        model.receive(snapshot(failed: 1, thread: "c"), at: later)
        XCTAssertEqual(model.display(at: later, preset: .standard).rim, .failed)
    }

    func testQuietHours() throws {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = try XCTUnwrap(TimeZone(secondsFromGMT: 0))
        let range = try XCTUnwrap(QuietHours("22:00-07:00"))
        XCTAssertTrue(range.contains(now, calendar: calendar))
        XCTAssertTrue(range.contains(now.addingTimeInterval(-7200), calendar: calendar))
        let end = now.addingTimeInterval(7 * 3600)
        XCTAssertEqual(range.nextChange(after: now, calendar: calendar), end)
        XCTAssertFalse(range.contains(end, calendar: calendar))
        XCTAssertNil(QuietHours("11:00-11:00"))
        XCTAssertNil(QuietHours("11:60-12:00"))
    }

    func testPollSchedule() {
        var schedule = PollSchedule()
        XCTAssertNil(schedule.revision)
        XCTAssertEqual(schedule.success(rev: 0, elapsed: 0), 0.1)
        XCTAssertEqual(schedule.revision, 0)
        XCTAssertEqual(schedule.success(rev: 0, elapsed: 2), 13)
        XCTAssertEqual(schedule.success(rev: 0, elapsed: 45), 0)
        XCTAssertEqual(schedule.success(rev: 1, elapsed: 3), 0)
        XCTAssertEqual((0..<9).map { _ in schedule.failure() }, [0.5, 1, 2, 4, 8, 16, 30, 30, 30])
        XCTAssertNil(schedule.revision)
        _ = schedule.success(rev: 1, elapsed: 1)
        XCTAssertEqual(schedule.failure(), 0.5)
    }

    func testDynamicIslandInScreenCoordinates() throws {
        let placement = Placement(
            screen: CGRect(x: 0, y: 0, width: 1736, height: 1133), inset: 40,
            left: CGRect(x: 0, y: 1093, width: 838.5, height: 40),
            right: CGRect(x: 897.5, y: 1093, width: 838.5, height: 40))
        let island = try XCTUnwrap(placement.island)
        XCTAssertEqual(island.offsetBy(dx: placement.frame.minX, dy: placement.frame.minY),
                       CGRect(x: 838.5, y: 1093, width: 59, height: 40))
        XCTAssertGreaterThanOrEqual(placement.frame.width, 140)
    }

    func testPlacementOnSecondaryDisplay() throws {
        let screen = CGRect(x: -1600, y: -100, width: 1600, height: 1000)
        let area = CGRect(x: 0, y: 0, width: 710, height: 32)
        let placement = Placement(screen: screen, inset: 32, left: area, right: area)
        XCTAssertEqual(placement.frame.midX, -800)
        XCTAssertEqual(placement.frame.maxY, 900)
        XCTAssertEqual(try XCTUnwrap(placement.island).width, 180)
        let fallback = Placement(screen: screen, inset: 0, left: nil, right: nil)
        XCTAssertNil(fallback.island)
        XCTAssertEqual(fallback.frame.midX, -800)
        XCTAssertEqual(fallback.frame.maxY, 900)
    }
}
