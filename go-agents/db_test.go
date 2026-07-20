// file: go-agents/db_test.go
package main

import (
	"context"
	"testing"
)

func TestGetRoutingRule_Found(t *testing.T) {
	mock := &MockQuerier{
		RoutingRules: map[string]string{
			"1027700132195:invoice": "executor-uuid-001",
		},
	}

	id, err := mock.GetRoutingRule(context.Background(), "1027700132195", "invoice")
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if id != "executor-uuid-001" {
		t.Errorf("expected 'executor-uuid-001', got '%s'", id)
	}
}

func TestGetRoutingRule_NotFound(t *testing.T) {
	mock := &MockQuerier{
		RoutingRules: map[string]string{},
	}

	id, err := mock.GetRoutingRule(context.Background(), "1027700132195", "invoice")
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if id != "" {
		t.Errorf("expected empty string, got '%s'", id)
	}
}

func TestGetFirstExecutorByRole_Found(t *testing.T) {
	mock := &MockQuerier{
		FirstExecutors: map[string]string{
			"1027700132195:executor": "executor-uuid-002",
		},
	}

	id, err := mock.GetFirstExecutorByRole(context.Background(), "1027700132195", "executor")
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if id != "executor-uuid-002" {
		t.Errorf("expected 'executor-uuid-002', got '%s'", id)
	}
}

func TestGetFirstExecutorByRole_NotFound(t *testing.T) {
	mock := &MockQuerier{
		FirstExecutors: map[string]string{},
	}

	id, err := mock.GetFirstExecutorByRole(context.Background(), "1027700132195", "executor")
	if err == nil {
		t.Fatal("expected error, got nil")
	}
	if id != "" {
		t.Errorf("expected empty string, got '%s'", id)
	}
}

func TestGetRoutingRule_CustomFunc(t *testing.T) {
	called := false
	mock := &MockQuerier{
		GetRoutingRuleFunc: func(ctx context.Context, companyOgrn, docType string) (string, error) {
			called = true
			return "custom-executor", nil
		},
	}

	id, err := mock.GetRoutingRule(context.Background(), "test-ogrn", "contract")
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if !called {
		t.Error("custom function was not called")
	}
	if id != "custom-executor" {
		t.Errorf("expected 'custom-executor', got '%s'", id)
	}
}

func TestGetFirstExecutorByRole_CustomFunc(t *testing.T) {
	called := false
	mock := &MockQuerier{
		GetExecutorByRoleFunc: func(ctx context.Context, companyOgrn, role string) (string, error) {
			called = true
			return "custom-admin", nil
		},
	}

	id, err := mock.GetFirstExecutorByRole(context.Background(), "test-ogrn", "admin")
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if !called {
		t.Error("custom function was not called")
	}
	if id != "custom-admin" {
		t.Errorf("expected 'custom-admin', got '%s'", id)
	}
}

func TestMockQuerier_Close(t *testing.T) {
	mock := &MockQuerier{}
	mock.Close()
}

func TestWorkerWithMockDB(t *testing.T) {
	mock := &MockQuerier{
		RoutingRules: map[string]string{
			"1027700132195:invoice": "mock-executor-invoice",
		},
	}

	tmpFile, err := createTempInvoiceFile()
	if err != nil {
		t.Fatal(err)
	}
	defer removeTempFile(tmpFile.Name())

	jobs := make(chan DocumentJob, 1)
	results := make(chan ProcessedResult, 1)

	go worker(context.Background(), 99, jobs, results, mock)

	jobs <- DocumentJob{
		DocumentID:  "test-mock-001",
		CompanyOgrn: "1027700132195",
		FilePath:    tmpFile.Name(),
	}
	close(jobs)

	select {
	case res := <-results:
		if res.ExecutorID != "mock-executor-invoice" {
			t.Errorf("expected executor 'mock-executor-invoice', got '%s'", res.ExecutorID)
		}
		if res.DocType != "invoice" {
			t.Errorf("expected type 'invoice', got '%s'", res.DocType)
		}
	case <-timeoutCh():
		t.Fatal("timeout: no result from worker")
	}
}

func TestWorkerWithMockDB_Fallback(t *testing.T) {
	mock := &MockQuerier{
		RoutingRules: map[string]string{},
		FirstExecutors: map[string]string{
			"1027700132195:executor": "fallback-executor-001",
		},
	}

	tmpFile, err := createTempContractFile()
	if err != nil {
		t.Fatal(err)
	}
	defer removeTempFile(tmpFile.Name())

	jobs := make(chan DocumentJob, 1)
	results := make(chan ProcessedResult, 1)

	go worker(context.Background(), 98, jobs, results, mock)

	jobs <- DocumentJob{
		DocumentID:  "test-mock-002",
		CompanyOgrn: "1027700132195",
		FilePath:    tmpFile.Name(),
	}
	close(jobs)

	select {
	case res := <-results:
		if res.ExecutorID != "fallback-executor-001" {
			t.Errorf("expected fallback executor 'fallback-executor-001', got '%s'", res.ExecutorID)
		}
	case <-timeoutCh():
		t.Fatal("timeout: no result from worker")
	}
}

func TestWorkerWithMockDB_NoExecutor(t *testing.T) {
	mock := &MockQuerier{
		RoutingRules:   map[string]string{},
		FirstExecutors: map[string]string{},
	}

	tmpFile, err := createTempContractFile()
	if err != nil {
		t.Fatal(err)
	}
	defer removeTempFile(tmpFile.Name())

	jobs := make(chan DocumentJob, 1)
	results := make(chan ProcessedResult, 1)

	go worker(context.Background(), 97, jobs, results, mock)

	jobs <- DocumentJob{
		DocumentID:  "test-mock-003",
		CompanyOgrn: "1027700132195",
		FilePath:    tmpFile.Name(),
	}
	close(jobs)

	select {
	case res := <-results:
		if res.ExecutorID != "" {
			t.Errorf("expected empty executor, got '%s'", res.ExecutorID)
		}
	case <-timeoutCh():
		t.Fatal("timeout: no result from worker")
	}
}
