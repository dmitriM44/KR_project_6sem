// file: go-agents/main.go
package main

import (
	"context"
	"fmt"
	"log"
	"net/http"
	"os"
	"os/signal"
	"sync"
	"syscall"

	"github.com/gin-gonic/gin"
	"github.com/nats-io/nats.go"
)

func main() {
	natsURL := os.Getenv("NATS_URL")
	if natsURL == "" {
		natsURL = "nats://nats:4222"
	}

	nc, err := nats.Connect(natsURL)
	if err != nil {
		log.Fatalf("Failed to connect to NATS: %v", err)
	}
	defer nc.Close()

	fmt.Println("[main] Connected to NATS, starting worker pool...")

	var db *PgQuerier
	databaseURL := os.Getenv("DATABASE_URL")
	if databaseURL == "" {
		databaseURL = "postgresql://docflow:docflow@postgres:5432/docflow"
	}

	db, err = NewRouterDB(databaseURL)
	if err != nil {
		log.Printf("[main] WARNING: Failed to connect to PostgreSQL: %v (routing disabled)", err)
		db = nil
	} else {
		defer db.Close()
	}

	var wg sync.WaitGroup
	ctx, cancel := context.WithCancel(context.Background())

	wg.Add(1)
	go func() {
		defer wg.Done()
		StartWorkerPool(ctx, nc, 3, db)
	}()

	r := gin.Default()

	r.GET("/health", func(c *gin.Context) {
		dbStatus := "disconnected"
		if db != nil && db.Conn != nil {
			dbStatus = "ok"
		}
		c.JSON(http.StatusOK, gin.H{
			"service":  "go-agent",
			"nats":     nc.IsConnected(),
			"database": dbStatus,
			"version":  "0.1.0-demo",
		})
	})

	srv := &http.Server{
		Addr:    ":8080",
		Handler: r,
	}

	go func() {
		if err := srv.ListenAndServe(); err != nil && err != http.ErrServerClosed {
			log.Fatalf("Failed to start server: %v", err)
		}
	}()

	quit := make(chan os.Signal, 1)
	signal.Notify(quit, syscall.SIGINT, syscall.SIGTERM)
	<-quit

	log.Println("[main] Shutting down gracefully...")

	cancel()

	nc.Close()

	if db != nil {
		db.Close()
	}

	wg.Wait()

	log.Println("[main] Shutdown complete")
}
