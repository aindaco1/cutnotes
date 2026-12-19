import AppKit
import SwiftUI

@main
struct CutNotesApp: App {
    @State private var store = CutNotesStore()
    @StateObject private var updates = AppUpdateController(checkingOnLaunch: true)

    var body: some Scene {
        WindowGroup {
            ContentView(store: store, updates: updates)
                .frame(minWidth: 720, minHeight: 620)
                .preferredColorScheme(.dark)
                .onAppear {
                    #if SIRI_PREVIEW && os(macOS) && arch(arm64) && compiler(>=6.4) && canImport(AppIntents, _version: 301.2.12.2)
                    if #available(macOS 27.3, *) { CutNotesStatusIntent.owner = store }
                    #endif
                    NSApp.setActivationPolicy(.regular)
                    NSApp.activate(ignoringOtherApps: true)
                }
        }
        .defaultSize(width: 820, height: 760)
        .windowResizability(.contentMinSize)
        .commands {
            CommandGroup(after: .newItem) {
                Button("Install cutnotes Command…") {
                    Task { await store.installCommand() }
                }
                Divider()
                Button("Export Diagnostics…", action: store.exportDiagnostics)
            }
        }
    }
}
