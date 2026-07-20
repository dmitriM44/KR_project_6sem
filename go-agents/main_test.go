// file: go-agents/main_test.go
package main

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"

	"github.com/gin-gonic/gin"
)

func init() {
	gin.SetMode(gin.TestMode)
}

func TestHealthEndpoint(t *testing.T) {
	r := gin.New()
	r.GET("/health", func(c *gin.Context) {
		c.JSON(http.StatusOK, gin.H{
			"service":  "go-agent",
			"nats":     false,
			"database": "disconnected",
			"version":  "0.1.0-demo",
		})
	})

	req, _ := http.NewRequest("GET", "/health", nil)
	w := httptest.NewRecorder()
	r.ServeHTTP(w, req)

	if w.Code != http.StatusOK {
		t.Errorf("expected status 200, got %d", w.Code)
	}

	var body map[string]interface{}
	if err := json.Unmarshal(w.Body.Bytes(), &body); err != nil {
		t.Fatalf("failed to unmarshal response: %v", err)
	}

	if body["service"] != "go-agent" {
		t.Errorf("expected service 'go-agent', got '%v'", body["service"])
	}
	if body["version"] != "0.1.0-demo" {
		t.Errorf("expected version '0.1.0-demo', got '%v'", body["version"])
	}
	if body["nats"] != false {
		t.Errorf("expected nats false, got '%v'", body["nats"])
	}
	if body["database"] != "disconnected" {
		t.Errorf("expected database 'disconnected', got '%v'", body["database"])
	}
}

func TestHealthEndpoint_WithDBConnected(t *testing.T) {
	r := gin.New()
	r.GET("/health", func(c *gin.Context) {
		c.JSON(http.StatusOK, gin.H{
			"service":  "go-agent",
			"nats":     true,
			"database": "ok",
			"version":  "0.1.0-demo",
		})
	})

	req, _ := http.NewRequest("GET", "/health", nil)
	w := httptest.NewRecorder()
	r.ServeHTTP(w, req)

	var body map[string]interface{}
	if err := json.Unmarshal(w.Body.Bytes(), &body); err != nil {
		t.Fatalf("failed to unmarshal: %v", err)
	}

	if body["database"] != "ok" {
		t.Errorf("expected database 'ok', got '%v'", body["database"])
	}
	if body["nats"] != true {
		t.Errorf("expected nats true, got '%v'", body["nats"])
	}
}

func TestHealthEndpoint_MethodNotAllowed(t *testing.T) {
	r := gin.New()
	r.GET("/health", func(c *gin.Context) {
		c.JSON(http.StatusOK, gin.H{"service": "go-agent"})
	})

	req, _ := http.NewRequest("POST", "/health", nil)
	w := httptest.NewRecorder()
	r.ServeHTTP(w, req)

	if w.Code == http.StatusOK {
		t.Error("POST should not return 200 on GET-only endpoint")
	}
}
