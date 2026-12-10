package main

import (
    "fmt"
    "os"
    "os/exec"
    "os/signal"
    "path/filepath"
    "syscall"
    "unsafe"
)

func errorDialog(message string) {
    user32 := syscall.NewLazyDLL("user32.dll")
    proc := user32.NewProc("MessageBoxW")
    msg, _ := syscall.UTF16PtrFromString(message)
    caption, _ := syscall.UTF16PtrFromString("Portal DFM")
    proc.Call(0, uintptr(unsafe.Pointer(msg)), uintptr(unsafe.Pointer(caption)), 0x10)
}

func main() {
    kernel32 := syscall.NewLazyDLL("kernel32.dll")
    kernel32.NewProc("SetConsoleOutputCP").Call(65001)
    signal.Ignore(os.Interrupt) // The Python child handles the console control event.
    path, err := os.Executable()
    if err != nil {
        errorDialog("Não foi possível localizar a pasta do Portal DFM.")
        os.Exit(1)
    }
    root := filepath.Dir(path)
    python := filepath.Join(root, "runtime", "python.exe")
    script := filepath.Join(root, "app", "desktop_start.py")
    for _, required := range []string{python, script} {
        if _, err = os.Stat(required); err != nil {
            errorDialog("Extraia todo o conteúdo do ZIP antes de abrir o Portal DFM. Mantenha o executável e as pastas juntos.")
            os.Exit(1)
        }
    }
    cmd := exec.Command(python, "-B", "-X", "utf8", script)
    cmd.Dir = filepath.Join(root, "app")
    cmd.Stdin, cmd.Stdout, cmd.Stderr = os.Stdin, os.Stdout, os.Stderr
    fmt.Println("Portal DFM — iniciando a prévia local…")
    if err = cmd.Run(); err != nil {
        errorDialog("Não foi possível iniciar o Portal DFM. Confira a mensagem no console e mantenha todas as pastas do pacote juntas.")
        os.Exit(1)
    }
}
