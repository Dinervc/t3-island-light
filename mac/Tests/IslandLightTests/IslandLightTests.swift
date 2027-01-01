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

    func testPillMeasurementAndPlacement() throws {
        // Reproduce the native-resolution top strip using a synthetic pill.
        let sample = CGRect(x: 788, y: 0, width: 160, height: 44)
        let pixels = CGRect(x: 102, y: 17, width: 116, height: 62)
        let path = CGPath(roundedRect: pixels, cornerWidth: 31, cornerHeight: 31, transform: nil)
        let shape = try XCTUnwrap(IslandMeasurement.trace(width: 320, height: 88, anchorY: 40) { x, y in
            path.contains(CGPoint(x: CGFloat(x) + 0.5, y: CGFloat(y) + 0.5))
        })
        XCTAssertEqual(shape.bounds, pixels)
        let screen = CGRect(x: 0, y: 0, width: 1736, height: 1133)
        let placement = Placement(screen: screen, sample: sample,
                                  geometry: shape.scaled(by: 0.5), inset: 40)
        let island = try XCTUnwrap(placement.island)
        XCTAssertEqual(island.offsetBy(dx: placement.frame.minX, dy: placement.frame.minY),
                       CGRect(x: 839, y: 1093.5, width: 58, height: 31))
        XCTAssertEqual(placement.badgeAnchor.y, island.midY)
        XCTAssertLessThan(placement.badgeAnchor.x, island.minX)
        XCTAssertGreaterThanOrEqual(placement.badgeAnchor.x, 140)
    }

    func testActivityOutlineSkipsContentAndFollowsCursor() throws {
        let screen = CGRect(x: 0, y: 0, width: 1736, height: 1133)
        let sample = CGRect(x: 628, y: 0, width: 480, height: 160)
        func track(_ rect: CGRect, radius: CGFloat) throws -> Placement {
            let shape = CGPath(roundedRect: rect, cornerWidth: radius, cornerHeight: radius, transform: nil)
            let geometry = try XCTUnwrap(IslandMeasurement.trace(width: 960, height: 320, anchorY: 40) { x, y in
                // A privacy dot and a slider interrupt the center row and column.
                if rect.width > 160 && (530..<540).contains(x) && (36..<49).contains(y) { return false }
                if (340..<620).contains(x) && (85..<93).contains(y) { return false }
                return shape.contains(CGPoint(x: CGFloat(x) + 0.5, y: CGFloat(y) + 0.5))
            })
            XCTAssertEqual(geometry.bounds, rect)
            XCTAssertEqual(geometry.radius, radius, accuracy: 3)
            return Placement(screen: screen, sample: sample, geometry: geometry.scaled(by: 0.5), inset: 40)
        }
        let compact = try track(CGRect(x: 422, y: 17, width: 116, height: 62), radius: 31)
        let hover = try track(CGRect(x: 418, y: 11, width: 132, height: 72), radius: 36)
        let mic = try track(CGRect(x: 344, y: 8, width: 294, height: 76), radius: 38)
        let hud = try track(CGRect(x: 162, y: 3, width: 636, height: 172), radius: 86)
        let card = try track(CGRect(x: 162, y: 3, width: 636, height: 260), radius: 52)
        XCTAssertLessThan(compact.expansion, hover.expansion)
        XCTAssertLessThan(hover.expansion, mic.expansion)
        XCTAssertLessThan(mic.expansion, hud.expansion)
        XCTAssertLessThan(card.radius, try XCTUnwrap(card.island).height / 2)
        XCTAssertEqual(hover.frame.minX + (try XCTUnwrap(hover.island)).midX, 870)
        XCTAssertLessThan(hud.frame.minX + hud.badgeAnchor.x, compact.frame.minX + compact.badgeAnchor.x)
    }

    func testGrayActivityBorderInNativePixelBuffer() throws {
        let flags = CGBitmapInfo.byteOrder32Little.rawValue | CGImageAlphaInfo.premultipliedFirst.rawValue
        let context = try XCTUnwrap(CGContext(data: nil, width: 480, height: 160, bitsPerComponent: 8,
                                               bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: flags))
        context.translateBy(x: 0, y: 160)
        context.scaleBy(x: 1, y: -1)
        context.setShouldAntialias(false)
        context.setFillColor(gray: 1, alpha: 1)
        context.fill(CGRect(x: 0, y: 0, width: 480, height: 160))
        let outer = CGRect(x: 104, y: 8, width: 294, height: 76)
        for inset in [CGFloat(0), 5] {
            let radius = outer.height / 2 - inset
            context.setFillColor(gray: inset == 0 ? 0.2 : 0, alpha: 1)
            context.addPath(CGPath(roundedRect: outer.insetBy(dx: inset, dy: inset),
                                   cornerWidth: radius, cornerHeight: radius, transform: nil))
            context.fillPath()
        }
        let image = try XCTUnwrap(context.makeImage())
        let geometry = try XCTUnwrap(IslandMeasurement.measure(image, anchorY: 40))
        XCTAssertEqual(geometry.bounds, outer)
        XCTAssertEqual(geometry.radius, 38)
    }

    func testMeasurementRejectsBlankOrRectangularAreas() {
        XCTAssertNil(IslandMeasurement.trace(width: 320, height: 88, anchorY: 40) { _, _ in false })
        XCTAssertNil(IslandMeasurement.trace(width: 320, height: 88, anchorY: 40) { _, _ in true })
        XCTAssertNil(IslandMeasurement.trace(width: 320, height: 88, anchorY: 40) { x, y in
            (102..<218).contains(x) && (17..<79).contains(y)
        })
    }

    func testPlacementOnSecondaryDisplay() throws {
        let screen = CGRect(x: -1600, y: -100, width: 1600, height: 1000)
        let sample = CGRect(x: -864, y: 200, width: 128, height: 36)
        let measured = CGRect(x: 16, y: 6, width: 96, height: 24)
        let placement = Placement(screen: screen, sample: sample, geometry: IslandGeometry(bounds: measured, radius: 12), inset: 32)
        let island = try XCTUnwrap(placement.island)
        XCTAssertEqual(placement.frame.minX + island.midX, -800)
        XCTAssertEqual(placement.frame.minY + island.maxY, 894)
        let unavailable = Placement(screen: screen, sample: sample, geometry: nil, inset: 32)
        XCTAssertNil(unavailable.island)
        XCTAssertLessThan(unavailable.frame.minX + unavailable.badgeAnchor.x, sample.minX)
        let fallback = Placement(screen: screen, sample: nil, geometry: nil, inset: 32)
        XCTAssertNil(fallback.island)
        XCTAssertEqual(fallback.frame.midX, -800)
        XCTAssertEqual(fallback.frame.maxY, 900)
    }
}
