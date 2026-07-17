// file: go-agents/worker_test.go
package main

import (
	"testing"
	"time"
)

func TestWorkerClassification(t *testing.T) {
	jobs := make(chan DocumentJob, 1)
	results := make(chan ClassificationResult, 1)

	go worker(0, jobs, results)

	jobs <- DocumentJob{ID: 1, Path: "/test.pdf"}
	close(jobs)

	select {
	case res := <-results:
		if res.Status != "classified" {
			t.Errorf("expected status 'classified', got '%s'", res.Status)
		}
		if res.ID != 1 {
			t.Errorf("expected ID 1, got %d", res.ID)
		}
		if res.Confidence < 0.85 || res.Confidence > 1.0 {
			t.Errorf("confidence out of range: %f", res.Confidence)
		}
		if res.Type == "" {
			t.Error("expected non-empty Type")
		}
	case <-time.After(2 * time.Second):
		t.Fatal("timeout: no result received from worker")
	}
}
