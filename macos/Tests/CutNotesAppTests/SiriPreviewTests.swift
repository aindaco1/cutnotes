#if SIRI_PREVIEW && os(macOS) && arch(arm64) && compiler(>=6.4) && canImport(AppIntents, _version: 301.2.12.2)
import AppIntents
import XCTest
import CutNotesCore

@testable import CutNotesApp

@available(macOS 27.3, *)
@MainActor
final class SiriPreviewTests: XCTestCase {
    func testReviewContractAndArguments() async throws {
        let command = try CLICommandBuilder(executable: URL(fileURLWithPath: "/tmp/cutnotes"))
        let source = URL(fileURLWithPath: "/tmp/one cut.txt")
        XCTAssertEqual(try command.review(source, minutes: 0..<15).arguments,
                       ["review", source.path, "--minutes", "0", "15", "--json", "--progress-fd", "3"])
        XCTAssertEqual(try command.review(source, minutes: nil).arguments,
                       ["review", source.path, "--untimed", "--json", "--progress-fd", "3"])
        let json = #"{"schema_version":"cutnotes.review.v1","lines":["Hold it."]}"#
        let review = try NoteReview(Data(json.utf8), minutes: nil)
        XCTAssertEqual(review.lines, ["Hold it."])
        XCTAssertTrue(review.stepThrough)
        XCTAssertThrowsError(try NoteReview(Data(json.replacingOccurrences(of: "v1", with: "v2").utf8), minutes: nil))
        do {
            _ = try await ReviewUntimedNotesIntent().perform()
            XCTFail("Requires a completed session")
        } catch NoteReview.Failure.unavailable {}
    }

    func testStatusIsBoundedAndUnavailableBeforeLaunch() async throws {
        let report = CutNotesStatusIntent.status
        XCTAssertEqual(report(false, false, nil), "Idle")
        XCTAssertEqual(report(true, true, nil), "Starting recording")
        XCTAssertEqual(report(true, true, "recording"), "Recording")
        XCTAssertEqual(report(true, true, "recording-paused"), "Recording paused")
        XCTAssertEqual(report(true, false, "private stage"), "Processing")
        XCTAssertEqual(report(false, false, "recording"), "Idle")
        let result = try await CutNotesStatusIntent().perform()
        XCTAssertEqual(result.value, "Status unavailable")
    }
}
#endif
