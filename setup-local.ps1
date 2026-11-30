$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path -LiteralPath .env)) {
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    function New-LocalSecret {
        $bytes = [byte[]]::new(32)
        $rng.GetBytes($bytes)
        return [BitConverter]::ToString($bytes).Replace('-', '').ToLowerInvariant()
    }
    $password = New-LocalSecret
    $secret = New-LocalSecret
    $config = (Get-Content .env.example) -replace '^POSTGRES_PASSWORD=$', "POSTGRES_PASSWORD=$password" -replace '^JWT_SECRET=$', "JWT_SECRET=$secret" -replace '^DATABASE_URL=$', "DATABASE_URL=postgresql+psycopg://itdesk:${password}@127.0.0.1:55432/itdesk" -replace '^TEST_DATABASE_URL=$', "TEST_DATABASE_URL=postgresql+psycopg://itdesk:${password}@127.0.0.1:55432/itdesk_test"
    Set-Content -Encoding ascii -LiteralPath .env -Value $config
}
