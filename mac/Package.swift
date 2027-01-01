// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "IslandLight",
    platforms: [.macOS(.v13)],
    targets: [
        .executableTarget(name: "IslandLight"),
        .testTarget(name: "IslandLightTests", dependencies: ["IslandLight"])
    ]
)
