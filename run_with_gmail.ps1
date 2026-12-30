$ErrorActionPreference = "Stop"

$gmailAddress = Read-Host "Gmail address used to send verification email"
if ($gmailAddress -notmatch '^[^@\s]+@[^@\s]+\.[^@\s]+$') {
    Write-Error "Enter a valid Gmail address."
    exit 1
}

$secureAppPassword = Read-Host "Google App Password (input is hidden)" -AsSecureString
$passwordPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureAppPassword)

try {
    $appPassword = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($passwordPointer)
    $appPassword = $appPassword -replace '\s', ''
    if (-not $appPassword) {
        Write-Error "The App Password cannot be empty."
        exit 1
    }

    $env:SMTP_HOST = "smtp.gmail.com"
    $env:SMTP_PORT = "587"
    $env:SMTP_USERNAME = $gmailAddress
    $env:SMTP_PASSWORD = $appPassword
    $env:SMTP_FROM = $gmailAddress
    $env:APP_BASE_URL = "http://127.0.0.1:5001"
    $env:PORT = "5001"

    Write-Host "Starting the email-enabled tracker at http://127.0.0.1:5001"
    Write-Host "Keep this window open while using the app. Press Ctrl+C to stop it."
    python app.py
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
}
finally {
    $env:SMTP_PASSWORD = $null
    if ($passwordPointer -ne [IntPtr]::Zero) {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($passwordPointer)
    }
    if ($secureAppPassword) {
        $secureAppPassword.Dispose()
    }
    Remove-Variable appPassword -ErrorAction SilentlyContinue
}
