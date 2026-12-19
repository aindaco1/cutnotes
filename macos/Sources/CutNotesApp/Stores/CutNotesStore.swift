import AppKit
import CutNotesCore
import Foundation
import Observation

@MainActor
@Observable
final class CutNotesStore {
    var workflow: AppWorkflow = .record
    var title = ""
    var context = ""
    var sourceURL: URL?
    var doctor: DoctorPayload?
    var progress: CLIProgressEvent?
    var result: CLIResultPayload?
    var failure: PresentedFailure?
    var isRunning = false
    var isRecording = false
    var isRecordingPaused = false
    var notice: String?

    var outputRootPath: String { didSet { defaults.set(outputRootPath, forKey: Keys.outputRoot) } }
    var language: String { didSet { defaults.set(language, forKey: Keys.language) } }
    var transcriber: CutNotesTranscriber { didSet { defaults.set(transcriber.rawValue, forKey: Keys.transcriber) } }
    var formatter: CutNotesFormatter { didSet { defaults.set(formatter.rawValue, forKey: Keys.formatter) } }
    var microphoneIndex: Int? { didSet { defaults.set(microphoneIndex, forKey: Keys.microphone) } }
    var whisperModel: String { didSet { defaults.set(whisperModel, forKey: Keys.whisperModel) } }
    var codexModel: String { didSet { defaults.set(codexModel, forKey: Keys.codexModel) } }
    var transcriptOnly = false

    private let defaults: UserDefaults
    private let client = SubprocessCLIClient()

    private enum Keys {
        static let outputRoot = "outputRoot"
        static let language = "language"
        static let transcriber = "transcriber"
        static let formatter = "formatter"
        static let microphone = "microphoneIndex"
        static let microphonePreferenceVersion = "microphonePreferenceVersion"
        static let whisperModel = "whisperModel"
        static let codexModel = "codexModel"
    }

    init(defaults: UserDefaults = .standard) {
        self.defaults = defaults
        outputRootPath = defaults.string(forKey: Keys.outputRoot)
            ?? FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Desktop").path
        language = defaults.string(forKey: Keys.language) ?? "en"
        transcriber = CutNotesTranscriber(
            rawValue: defaults.string(forKey: Keys.transcriber) ?? "parakeet"
        ) ?? .parakeet
        let savedFormatter = CutNotesFormatter(
            rawValue: defaults.string(forKey: Keys.formatter) ?? "gemma"
        ) ?? .gemma
        formatter = savedFormatter == .none ? .gemma : savedFormatter
        if defaults.integer(forKey: Keys.microphonePreferenceVersion) < 1 {
            microphoneIndex = nil
            defaults.removeObject(forKey: Keys.microphone)
            defaults.set(1, forKey: Keys.microphonePreferenceVersion)
        } else {
            microphoneIndex = defaults.object(forKey: Keys.microphone) as? Int
        }
        whisperModel = defaults.string(forKey: Keys.whisperModel) ?? ""
        codexModel = defaults.string(forKey: Keys.codexModel) ?? ""
        transcriptOnly = savedFormatter == .none
    }

    var selectedMicrophoneName: String {
        guard let microphoneIndex,
              let microphone = doctor?.microphones.first(where: { $0.index == microphoneIndex })
        else { return "System Default" }
        return microphone.name
    }

    var canRun: Bool {
        !isRunning && !title.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
            && (workflow == .record || sourceURL != nil)
    }

    func supportReport() -> CutNotesSupportReport {
        let progressStage = progress.map(\.stage).flatMap {
            CutNotesSupportState.progressStages.contains($0) ? $0 : nil
        }
        let failureCode = failure.map(\.code).map {
            CutNotesSupportState.failureCodes.contains($0) ? $0 : "unknown"
        }
        let selectedFormatter = formatter == .codex ? "codex" : "gemma"
        let selectedLanguage = CutNotesSupportState.languages.contains(language) ? language : "en"
        return CutNotesSupportReport(
            state: CutNotesSupportState(
                workflow: workflow.supportValue,
                isRunning: isRunning,
                isRecording: isRecording,
                isPaused: isRecordingPaused,
                hasSource: sourceURL != nil,
                transcriptOnly: transcriptOnly,
                language: selectedLanguage,
                transcriber: transcriber == .macwhisper ? "macwhisper" : "parakeet",
                formatter: selectedFormatter,
                usesSystemDefaultMicrophone: microphoneIndex == nil,
                microphoneCount: doctor?.microphones.count,
                coreHealthy: doctor?.healthy,
                defaultWorkflowReady: doctor?.defaultWorkflowReady,
                parakeetReady: doctor.map { $0.parakeet.state == "ready" },
                appleFormatterReady: nil,
                ffmpegAvailable: doctor.map { $0.ffmpeg.path != nil },
                macwhisperAvailable: doctor.map { $0.macwhisper.path != nil },
                codexAvailable: doctor.map { $0.codex.path != nil },
                progressStage: progressStage,
                failureCode: failureCode
            ),
            application: AppSupportPaths.applicationInfo()
        )
    }

    func refreshDoctor() async {
        do {
            let execution = try await client.run(try builder().doctor())
            guard !execution.standardOutput.isEmpty else { return }
            doctor = try ContractDecoder.decode(DoctorPayload.self, from: execution.standardOutput)
            if let languages = doctor?.parakeet.languages,
               !languages.isEmpty,
               !languages.contains(where: { $0.code == language }) {
                language = languages.first(where: { $0.code == "en" })?.code
                    ?? languages[0].code
            }
            if let microphoneIndex,
               doctor?.microphones.contains(where: { $0.index == microphoneIndex }) != true {
                self.microphoneIndex = nil
            }
        } catch {
            failure = presented(error)
        }
    }

    func run() async {
        guard canRun else { return }
        failure = nil
        result = nil
        progress = nil
        notice = nil
        isRunning = true
        isRecording = workflow == .record
        isRecordingPaused = false
        do {
            let command: CLICommand
            switch workflow {
            case .record:
                command = try builder().record(options: options(), microphoneIndex: microphoneIndex)
            case .importMedia:
                guard let sourceURL else { return }
                command = try builder().importMedia(sourceURL, options: options())
            case .format:
                guard let sourceURL else { return }
                command = try builder().formatTranscript(
                    sourceURL,
                    title: title,
                    formatter: formatter == .none ? .gemma : formatter,
                    codexModel: codexModel,
                    context: context
                )
            }
            let execution = try await client.run(command) { [weak self] event in
                await MainActor.run {
                    self?.progress = event
                    if event.stage == "recording-paused" {
                        self?.isRecording = true
                        self?.isRecordingPaused = true
                    } else if event.stage == "recording" {
                        self?.isRecording = true
                        self?.isRecordingPaused = false
                    } else {
                        self?.isRecording = false
                        self?.isRecordingPaused = false
                    }
                }
            }
            if execution.exitCode != 0 {
                throw decodeCLIError(execution.standardError, exitCode: execution.exitCode)
            }
            result = try ContractDecoder.decode(CLIResultPayload.self, from: execution.standardOutput)
            title = ""
            context = ""
            sourceURL = nil
        } catch {
            failure = presented(error)
        }
        isRecordingPaused = false
        isRecording = false
        isRunning = false
        await refreshDoctor()
    }

    func finishRecording() {
        Task {
            do { try await client.finishRecording() }
            catch { await MainActor.run { failure = presented(error) } }
        }
    }

    func toggleRecordingPause() {
        Task {
            do {
                if isRecordingPaused {
                    try await client.resumeRecording()
                } else {
                    try await client.pauseRecording()
                }
            } catch {
                await MainActor.run { failure = presented(error) }
            }
        }
    }

    func cancel() {
        Task {
            do { try await client.cancelCurrentCommand() }
            catch { await MainActor.run { failure = presented(error) } }
        }
    }

    func downloadModel(kind: CutNotesModelKind = .transcription) async {
        failure = nil
        isRunning = true
        do {
            let execution = try await client.run(try builder().downloadModel(kind: kind)) { [weak self] event in
                await MainActor.run { self?.progress = event }
            }
            if execution.exitCode != 0 {
                throw decodeCLIError(execution.standardError, exitCode: execution.exitCode)
            }
            _ = try ContractDecoder.decode(ModelPayload.self, from: execution.standardOutput)
            notice = kind == .formatting ? "Gemma is installed and verified. Formatting stays on this Mac." : "Parakeet v3 is installed and verified."
        } catch {
            failure = presented(error)
        }
        isRunning = false
        await refreshDoctor()
    }

    func importModel(from url: URL, kind: CutNotesModelKind = .transcription) async {
        failure = nil
        isRunning = true
        do {
            let execution = try await client.run(try builder().importModel(from: url, kind: kind))
            if execution.exitCode != 0 {
                throw decodeCLIError(execution.standardError, exitCode: execution.exitCode)
            }
            _ = try ContractDecoder.decode(ModelPayload.self, from: execution.standardOutput)
            notice = kind == .formatting ? "Gemma is installed and verified. Formatting stays on this Mac." : "Parakeet v3 is installed and verified."
        } catch {
            failure = presented(error)
        }
        isRunning = false
        await refreshDoctor()
    }

    func installCommand() async {
        do {
            try await CommandInstaller.install()
            notice = "Installed /usr/local/bin/cutnotes."
        } catch {
            failure = presented(error)
        }
    }

    func exportDiagnostics() {
        do {
            if let url = try DiagnosticsService.export(doctor: doctor) {
                notice = "Saved privacy-safe diagnostics to \(url.lastPathComponent)."
            }
        } catch {
            failure = presented(error)
        }
    }

    func openNotes() {
        guard let path = result?.paths.markdown ?? result?.paths.transcript else { return }
        NSWorkspace.shared.open(URL(fileURLWithPath: path))
    }

    func revealFolder() {
        guard let result else { return }
        let path = result.paths.sessionDirectory ?? result.paths.markdown ?? result.paths.transcript
        NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: path)])
    }

    private func options() throws -> PipelineOptions {
        let root = URL(fileURLWithPath: outputRootPath).standardizedFileURL
        guard root.path.hasPrefix("/") else {
            throw CLICommandError.pathMustBeAbsolute
        }
        return PipelineOptions(
            title: title,
            root: root,
            language: language,
            transcriber: transcriber,
            formatter: formatter,
            whisperModel: whisperModel,
            codexModel: codexModel,
            context: context,
            transcriptOnly: transcriptOnly
        )
    }

    #if SIRI_PREVIEW && os(macOS) && arch(arm64) && compiler(>=6.4) && canImport(AppIntents, _version: 301.2.12.2)
    var review: NoteReview?
    private var reviewing = false

    func showReview(minutes: Range<Int>?) async throws {
        guard !isRunning, !reviewing, review == nil, let current = result,
              current.paths.transcript.hasPrefix("/"), !Task.isCancelled
        else { throw NoteReview.Failure.unavailable }
        reviewing = true
        defer { reviewing = false }
        do {
            let url = URL(fileURLWithPath: current.paths.transcript)
            let command = try builder().review(url, minutes: minutes)
            let execution = try await SubprocessCLIClient().run(command)
            guard execution.exitCode == 0, !Task.isCancelled, !isRunning, result == current else {
                throw NoteReview.Failure.unavailable
            }
            review = try NoteReview(execution.standardOutput, minutes: minutes)
        } catch {
            throw NoteReview.Failure.unavailable
        }
    }
    #endif

    private func builder() throws -> CLICommandBuilder {
        try CLICommandBuilder(executable: cliExecutable())
    }

    private func cliExecutable() -> URL {
        if let override = ProcessInfo.processInfo.environment["CUTNOTES_APP_CLI"] {
            return URL(fileURLWithPath: override)
        }
        return Bundle.main.bundleURL
            .appendingPathComponent("Contents/Resources/CLI/bin/cutnotes")
    }

    private func decodeCLIError(_ data: Data, exitCode: Int32) -> Error {
        let lines = data.split(separator: 0x0A).reversed()
        for line in lines {
            if let payload = try? ContractDecoder.decode(
                CLIErrorPayload.self,
                from: Data(line),
                maximumBytes: 16 * 1_024
            ) {
                return payload
            }
        }
        return NSError(
            domain: "CutNotes.CLI",
            code: Int(exitCode),
            userInfo: [NSLocalizedDescriptionKey: "CutNotes stopped before completing the workflow."]
        )
    }

    private func presented(_ error: Error) -> PresentedFailure {
        if let payload = error as? CLIErrorPayload {
            return PresentedFailure(
                title: payload.code == "cancelled" ? "Cancelled" : "CutNotes could not finish",
                code: payload.code,
                message: payload.message,
                recovery: payload.recovery,
                audioPreserved: payload.preserved.audio,
                transcriptPreserved: payload.preserved.transcript
            )
        }
        let message = (error as? LocalizedError)?.errorDescription ?? error.localizedDescription
        return PresentedFailure(
            title: "CutNotes could not finish",
            code: "unknown",
            message: message,
            recovery: "Review the setup, then try again. Existing source files were not changed.",
            audioPreserved: false,
            transcriptPreserved: false
        )
    }
}
