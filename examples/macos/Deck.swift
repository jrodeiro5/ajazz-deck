// AKP153E rev. 2 demo. Run with --preview DIR before connecting hardware.
import AppKit
import IOKit.hid

// Logical keys run left to right, top to bottom.
let hardware: [UInt8] = [13, 10, 7, 4, 1, 14, 11, 8, 5, 2, 15, 12, 9, 6, 3]
var counts = Array(repeating: 0, count: hardware.count)
var device: IOHIDDevice?
var holds: [Int: DispatchWorkItem] = [:]
let prefix = Array("CRT\0\0".utf8)

func render(_ index: Int, rotated: Bool) -> NSBitmapImageRep {
    let c = CGContext(data: nil, width: 95, height: 95, bitsPerComponent: 8,
                      bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(),
                      bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
    if rotated { c.translateBy(x: 95, y: 0); c.rotate(by: .pi / 2) }
    NSGraphicsContext.saveGraphicsState()
    defer { NSGraphicsContext.restoreGraphicsState() }
    NSGraphicsContext.current = NSGraphicsContext(cgContext: c, flipped: false)
    NSColor.black.setFill()
    NSRect(x: 0, y: 0, width: 95, height: 95).fill()
    let count = counts[index]
    let symbol = count == 0 ? "\(index + 1).circle" : "checkmark.circle.fill"
    let style = NSImage.SymbolConfiguration(pointSize: 44, weight: .medium)
        .applying(.init(paletteColors: [.white]))
    if let image = NSImage(systemSymbolName: symbol, accessibilityDescription: nil)?
        .withSymbolConfiguration(style) {
        let size = image.size
        image.draw(in: NSRect(x: (95 - size.width) / 2, y: 24 + (71 - size.height) / 2,
                              width: size.width, height: size.height))
    }
    (count == 0 ? NSColor.systemTeal : NSColor.systemGreen).setFill()
    NSRect(x: 0, y: 0, width: 95, height: 24).fill()
    let label = NSAttributedString(string: "\(index + 1) · \(count)", attributes: [
        .font: NSFont.systemFont(ofSize: 16, weight: .heavy), .foregroundColor: NSColor.black])
    label.draw(at: NSPoint(x: (95 - label.size().width) / 2, y: 2))
    return NSBitmapImageRep(cgImage: c.makeImage()!)
}

func send(_ bytes: [UInt8]) {
    guard let device else { return }
    let report = bytes + Array(repeating: UInt8(0), count: 1024 - bytes.count)
    let rc = IOHIDDeviceSetReport(device, kIOHIDReportTypeOutput, 0, report, report.count)
    guard rc == kIOReturnSuccess else { fatalError("HID write failed: \(rc)") }
}

func draw(_ index: Int) {
    let tile = render(index, rotated: true)
    guard let jpeg = tile.representation(using: .jpeg, properties: [.compressionFactor: 0.9])
        else { fatalError("JPEG encoding failed") }
    let length = [24, 16, 8, 0].map { UInt8(truncatingIfNeeded: jpeg.count >> $0) }
    send(prefix + Array("BAT".utf8) + length + [hardware[index]])
    for offset in stride(from: 0, to: jpeg.count, by: 1024) {
        send(Array(jpeg[offset..<min(offset + 1024, jpeg.count)]))
    }
    send(prefix + Array("STP".utf8))
}

func handle(_ id: UInt8, _ state: UInt8) {
    guard let index = hardware.firstIndex(of: id) else { return }
    if state == 1, holds[index] == nil {
        let work = DispatchWorkItem {
            holds.removeValue(forKey: index)
            counts[index] = 0
            draw(index)
        }
        holds[index] = work
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.8, execute: work)
    } else if state == 0, let work = holds.removeValue(forKey: index) {
        work.cancel()
        counts[index] += 1
        draw(index)
    }
}

let args = CommandLine.arguments
if args.count == 3 && args[1] == "--preview" {
    let dir = URL(fileURLWithPath: args[2], isDirectory: true)
    try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
    for index in hardware.indices {
        let png = render(index, rotated: false).representation(using: .png, properties: [:])!
        try png.write(to: dir.appendingPathComponent("\(index + 1).png"))
    }
    exit(0)
}
guard args.count == 2 && args[1] == "--device" else {
    print("Usage: deck --preview DIR | --device")
    exit(2)
}

let manager = IOHIDManagerCreate(kCFAllocatorDefault, 0)
let buffer = UnsafeMutablePointer<UInt8>.allocate(capacity: 1024)
IOHIDManagerSetDeviceMatching(manager, [
    kIOHIDVendorIDKey: 0x0300, kIOHIDProductIDKey: 0x3010,
    kIOHIDPrimaryUsagePageKey: 0xFFA0
] as CFDictionary)
IOHIDManagerRegisterDeviceMatchingCallback(manager, { _, _, _, d in
    guard device == nil else { return }
    let rc = IOHIDDeviceOpen(d, 0)
    guard rc == kIOReturnSuccess else { fatalError("HID open failed: \(rc)") }
    device = d
    IOHIDDeviceRegisterInputReportCallback(d, buffer, 1024, { _, _, _, _, _, b, n in
        if n > 10 && b[0] == 65 && b[1] == 67 && b[2] == 75 { handle(b[9], b[10]) }
    }, nil)
    IOHIDDeviceScheduleWithRunLoop(d, CFRunLoopGetMain(), CFRunLoopMode.defaultMode.rawValue)
    send(prefix + Array("DIS".utf8))
    DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) {
        guard device == d else { return }
        send(prefix + Array("CLE".utf8) + [0, 0, 0, 0xff])
        send(prefix + Array("STP".utf8))
        hardware.indices.forEach(draw)
    }
}, nil)
IOHIDManagerRegisterDeviceRemovalCallback(manager, { _, _, _, d in
    guard device == d else { return }
    device = nil
    holds.values.forEach { $0.cancel() }
    holds.removeAll()
}, nil)
IOHIDManagerScheduleWithRunLoop(manager, CFRunLoopGetMain(), CFRunLoopMode.defaultMode.rawValue)
Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { _ in
    send(prefix + Array("LIG".utf8) + [0, 0, 80])
}
CFRunLoopRun()
