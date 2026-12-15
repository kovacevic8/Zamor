import SwiftUI

/// Zamor for iPhone: a native shell around the Zamor app (docs/DESIGN.md section 16, the VITAL
/// look). The screens themselves are the app served by a Zamor server; this target adds the
/// native launch, the connection screen and the web view that hosts them.
@main
struct ZamorApp: App {
    var body: some Scene {
        WindowGroup {
            RootView()
                .preferredColorScheme(.dark)
        }
    }
}
