$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
cargo build --locked --lib --bin bindings --features bindings
if ($LASTEXITCODE) { throw 'Bindings build failed' }
& target/debug/bindings.exe generate --library target/debug/cube.dll --language kotlin --out-dir android/app/src/main/java
if ($LASTEXITCODE) { throw 'Generation failed' }
cargo ndk -t arm64-v8a --platform 26 -o android/app/src/main/jniLibs build --locked --release --lib
if ($LASTEXITCODE) { throw 'Native build failed' }
gradle -p android assembleDebug
if ($LASTEXITCODE) { throw 'APK build failed' }

