// claudecast-pty runs a command in a pseudo-terminal and tells ttsd when its terminal tab gains or
// loses focus. Bytes pass through unchanged in both directions; the program inside still sees
// the focus reports it asked for.
package main

import (
	"bytes"
	"crypto/rand"
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"os/exec"
	"os/signal"
	"strings"
	"sync"
	"syscall"
	"time"

	"github.com/creack/pty"
	"golang.org/x/term"
)

const refocusAfter = 30 * time.Second

var (
	focusIn  = []byte("\x1b[I")
	focusOut = []byte("\x1b[O")
)

func main() {
	if len(os.Args) < 2 {
		fmt.Fprintln(os.Stderr, "usage: claudecast-pty <command> [args...]")
		os.Exit(2)
	}
	tab := newUUID()
	daemon := os.Getenv("CLAUDECAST_URL")
	if daemon == "" {
		daemon = "http://127.0.0.1:7789"
	}

	cmd := exec.Command(os.Args[1], os.Args[2:]...)
	cmd.Env = append(os.Environ(), "CLAUDECAST_TAB="+tab)
	ptmx, err := pty.Start(cmd)
	if err != nil {
		fmt.Fprintln(os.Stderr, "claudecast-pty:", err)
		os.Exit(1)
	}
	defer ptmx.Close()

	resize := make(chan os.Signal, 1)
	signal.Notify(resize, syscall.SIGWINCH)
	go func() {
		for range resize {
			_ = pty.InheritSize(os.Stdin, ptmx)
		}
	}()
	resize <- syscall.SIGWINCH

	forward := make(chan os.Signal, 1)
	signal.Notify(forward, syscall.SIGTERM, syscall.SIGHUP, syscall.SIGQUIT)
	go func() {
		for sig := range forward {
			_ = cmd.Process.Signal(sig)
		}
	}()

	// os.Exit skips defers, so the terminal is restored by hand on the way out.
	var state *term.State
	if term.IsTerminal(int(os.Stdin.Fd())) {
		state, _ = term.MakeRaw(int(os.Stdin.Fd()))
	}

	// A tab is opened by looking at it, and the terminal reports focus only on the next change.
	notify(daemon, "focus", tab)
	go pumpInput(ptmx, daemon, tab)
	_, _ = io.Copy(os.Stdout, ptmx)

	code := 0
	if err := cmd.Wait(); err != nil {
		var exit *exec.ExitError
		if errors.As(err, &exit) {
			code = exit.ExitCode()
		}
	}
	// The final blur goes through the queue too, so it cannot overtake a focus still in it.
	notifyLast(daemon, "blur", tab, 3*time.Second)
	signal.Stop(resize)
	if state != nil {
		_ = term.Restore(int(os.Stdin.Fd()), state)
	}
	os.Exit(code)
}

// pumpInput copies stdin into the pty and watches for focus reports, including ones split
// across two reads.
func pumpInput(ptmx *os.File, daemon, tab string) {
	buf := make([]byte, 32*1024)
	var tail []byte
	focused, lastFocus := true, time.Now()
	for {
		n, err := os.Stdin.Read(buf)
		if n > 0 {
			chunk := buf[:n]
			if _, werr := ptmx.Write(chunk); werr != nil {
				return
			}
			scan := append(tail, chunk...)
			events := focusEvents(scan)
			for _, event := range events {
				notify(daemon, event, tab)
				focused, lastFocus = event == "focus", time.Now()
			}
			// Typing means the tab has focus; repeating it heals a restarted ttsd.
			if len(events) == 0 && focused && time.Since(lastFocus) > refocusAfter {
				notify(daemon, "focus", tab)
				lastFocus = time.Now()
			}
			tail = append([]byte(nil), scan[max(0, len(scan)-2):]...)
			if bytes.HasSuffix(scan, focusIn) || bytes.HasSuffix(scan, focusOut) {
				tail = nil
			}
		}
		if err != nil {
			return
		}
	}
}

func focusEvents(b []byte) []string {
	var events []string
	for i := 0; i+3 <= len(b); i++ {
		switch {
		case bytes.Equal(b[i:i+3], focusIn):
			events = append(events, "focus")
		case bytes.Equal(b[i:i+3], focusOut):
			events = append(events, "blur")
		}
	}
	return events
}

var client = &http.Client{Timeout: 2 * time.Second}

// One sender keeps focus and blur in the order they happened; ttsd keeps whichever came last.
type event struct {
	daemon, name, tab string
	// Closed once this event is sent, for the caller that waits on it.
	sent chan struct{}
}

var (
	events      = make(chan event, 64)
	startSender sync.Once
)

func sender() {
	for e := range events {
		notifySync(e.daemon, e.name, e.tab)
		if e.sent != nil {
			close(e.sent)
		}
	}
}

// notify drops the event when the queue is full: a stopped ttsd must never block typing.
func notify(daemon, name, tab string) {
	startSender.Do(func() { go sender() })
	select {
	case events <- event{daemon, name, tab, nil}:
	default:
	}
}

// notifyLast queues an event behind the ones already waiting and returns once it is sent.
func notifyLast(daemon, name, tab string, wait time.Duration) {
	startSender.Do(func() { go sender() })
	e := event{daemon, name, tab, make(chan struct{})}
	timeout := time.After(wait)
	select {
	case events <- e:
	case <-timeout:
		return
	}
	select {
	case <-e.sent:
	case <-timeout:
	}
}

// notifySync ignores errors: a stopped ttsd must never break the terminal.
func notifySync(daemon, event, tab string) {
	body := strings.NewReader(fmt.Sprintf(`{"tab":%q}`, tab))
	resp, err := client.Post(daemon+"/"+event, "application/json", body)
	if err == nil {
		resp.Body.Close()
	}
}

func newUUID() string {
	b := make([]byte, 16)
	_, _ = rand.Read(b)
	b[6] = b[6]&0x0f | 0x40
	b[8] = b[8]&0x3f | 0x80
	return fmt.Sprintf("%x-%x-%x-%x-%x", b[0:4], b[4:6], b[6:8], b[8:10], b[10:])
}
