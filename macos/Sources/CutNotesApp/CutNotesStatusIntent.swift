#if SIRI_PREVIEW && os(macOS) && arch(arm64) && compiler(>=6.4) && canImport(AppIntents, _version: 301.2.12.2)
import AppIntents
import SwiftUI

@available(macOS 27.3, *)
@AppIntent(.tool)
struct CutNotesStatusIntent: AppIntent {
    static let title: LocalizedStringResource = "Check CutNotes Status"
    static let description = IntentDescription("Report whether CutNotes is idle, starting, recording, paused or processing.")
    static var supportedModes: IntentModes { .foreground }
    @MainActor static weak var owner: CutNotesStore?

    static func status(running: Bool, recording: Bool, stage: String?) -> String {
        guard running else { return "Idle" }
        guard recording else { return "Processing" }
        switch stage {
        case "recording-paused": return "Recording paused"
        case "recording": return "Recording"
        default: return "Starting recording"
        }
    }

    @MainActor
    func perform() async throws -> some IntentResult & ReturnsValue<String> & ProvidesDialog {
        let message = Self.owner.map {
            Self.status(running: $0.isRunning, recording: $0.isRecording, stage: $0.progress?.stage)
        } ?? "Status unavailable"
        return .result(value: message, dialog: "\(message)")
    }
}

@available(macOS 27.3, *)
@AppIntent(.tool)
struct ReviewCutNotesRangeIntent: AppIntent {
    static let title: LocalizedStringResource = "Review Notes by Cut Time"
    static let description = IntentDescription("Show the current transcript observations within a minute range of the edit. For the first fifteen minutes use zero to fifteen.")
    static var supportedModes: IntentModes { .foreground }
    static var authenticationPolicy: IntentAuthenticationPolicy { .requiresLocalDeviceAuthentication }
    @Parameter(title: "Start Minute", default: 0) var start: Int
    @Parameter(title: "End Minute", default: 15) var end: Int

    @MainActor func perform() async throws -> some IntentResult {
        guard start >= 0, end > start, let store = CutNotesStatusIntent.owner else {
            throw NoteReview.Failure.unavailable
        }
        try await store.showReview(minutes: start..<end)
        return .result()
    }
}

@available(macOS 27.3, *)
@AppIntent(.tool)
struct ReviewUntimedNotesIntent: AppIntent {
    static let title: LocalizedStringResource = "Review Untimed Notes"
    static let description = IntentDescription("Step through observations that have no cut time in the current CutNotes transcript.")
    static var supportedModes: IntentModes { .foreground }
    static var authenticationPolicy: IntentAuthenticationPolicy { .requiresLocalDeviceAuthentication }
    @MainActor func perform() async throws -> some IntentResult {
        guard let store = CutNotesStatusIntent.owner else { throw NoteReview.Failure.unavailable }
        try await store.showReview(minutes: nil)
        return .result()
    }
}

struct NoteReview: Identifiable {
    enum Failure: LocalizedError {
        case unavailable
        var errorDescription: String? { "Check the completed CutNotes session and review range, then try again." }
    }
    private struct Payload: Decodable {
        let schema_version: String
        let lines: [String]
    }
    let id = UUID()
    let title: String
    let lines: [String]
    let stepThrough: Bool

    init(_ data: Data, minutes: Range<Int>?) throws {
        let payload = try JSONDecoder().decode(Payload.self, from: data)
        guard payload.schema_version == "cutnotes.review.v1" else { throw Failure.unavailable }
        lines = payload.lines
        stepThrough = minutes == nil
        title = minutes.map { "Cut notes · \($0.lowerBound)–\($0.upperBound) min" } ?? "Notes without cut times"
    }
}

struct NoteReviewView: View {
    let review: NoteReview
    @State private var index = 0
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text(review.title).font(.title2.bold())
            ScrollView {
                LazyVStack(alignment: .leading, spacing: 12) {
                    if review.lines.isEmpty {
                        Text("No matching observations.").foregroundStyle(.secondary)
                    } else if review.stepThrough {
                        Text(review.lines[index])
                    } else {
                        ForEach(review.lines.indices, id: \.self) { row in
                            Text(review.lines[row])
                            Divider()
                        }
                    }
                }.textSelection(.enabled)
            }.id(index)
            HStack {
                if review.stepThrough && !review.lines.isEmpty {
                    Button("Previous") { index -= 1 }.disabled(index == 0)
                    Text("\(index + 1) of \(review.lines.count)").monospacedDigit()
                    Button("Next") { index += 1 }.disabled(index + 1 == review.lines.count)
                }
                Spacer()
                Button("Done") { dismiss() }.keyboardShortcut(.defaultAction)
            }
        }.padding(24).frame(width: 560, height: 360)
    }
}
#endif
