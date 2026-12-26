//
//  MJPilotApp.swift — iOS App 入口与根视图。
//
import SwiftUI

@main
struct MJPilotApp: App {
    @StateObject private var model = AppModel()

    var body: some Scene {
        WindowGroup {
            RootView()
                .environmentObject(model)
                .preferredColorScheme(.dark)
        }
    }
}

struct RootView: View {
    @EnvironmentObject var model: AppModel
    @Environment(\.scenePhase) private var scenePhase

    var body: some View {
        ZStack {
            BackdropView()
                .ignoresSafeArea()

            switch model.screen {
            case .home:
                HomeView()
            case .game:
                GameTableView()
            case .onlineLobby:
                OnlineLobbyView()
            }
        }
        .preferredColorScheme(.dark)
        .overlay(
            Group {
                if model.screen == .home, let toast = model.toast {
                    Text(toast)
                        .font(.system(size: 12, weight: .medium))
                        .foregroundColor(Color.white)
                        .multilineTextAlignment(.center)
                        .padding(.horizontal, 14)
                        .padding(.vertical, 8)
                        .background(Capsule().fill(Color(hex: 0x8A2921, alpha: 0.94)))
                        .overlay(Capsule().stroke(Palette.gold, lineWidth: 1))
                        .padding(.top, 8)
                        .padding(.horizontal, 24)
                        .transition(.opacity)
                        .accessibilityIdentifier("home.toast")
                }
            },
            alignment: .top
        )
        .animation(.easeInOut(duration: 0.16))
        .onChange(of: scenePhase) { phase in
            switch phase {
            case .background:
                model.applicationDidEnterBackground()
            case .active:
                model.applicationBecameActive()
            default:
                break
            }
        }
    }
}
