package main

import (
	"net/http"
	"net/http/httptest"
	"reflect"
	"sync"
	"testing"
	"time"
)

func TestFocusEvents(t *testing.T) {
	cases := map[string][]string{
		"":                nil,
		"hello":           nil,
		"\x1b[I":          {"focus"},
		"ab\x1b[Ocd":      {"blur"},
		"\x1b[O\x1b[I":    {"blur", "focus"},
		"\x1b[A\x1b[B":    nil,
		"\x1b[":           nil,
		"x\x1b[Iy\x1b[Oz": {"focus", "blur"},
	}
	for in, want := range cases {
		if got := focusEvents([]byte(in)); !reflect.DeepEqual(got, want) {
			t.Errorf("focusEvents(%q) = %v, want %v", in, got, want)
		}
	}
}

func TestNewUUIDIsVersion4(t *testing.T) {
	id := newUUID()
	if len(id) != 36 || id[14] != '4' {
		t.Errorf("newUUID() = %q, want a version 4 UUID", id)
	}
	if id == newUUID() {
		t.Error("newUUID() returned the same id twice")
	}
}

func TestEventsArriveInOrder(t *testing.T) {
	var (
		mu  sync.Mutex
		got []string
	)
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		mu.Lock()
		defer mu.Unlock()
		got = append(got, r.URL.Path)
	}))
	defer server.Close()
	for _, name := range []string{"focus", "blur", "focus", "blur"} {
		notify(server.URL, name, "tab")
	}
	notifyLast(server.URL, "focus", "tab", 2*time.Second)
	want := []string{"/focus", "/blur", "/focus", "/blur", "/focus"}
	mu.Lock()
	defer mu.Unlock()
	if !reflect.DeepEqual(got, want) {
		t.Errorf("events arrived as %v, want %v", got, want)
	}
}
