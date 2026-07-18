// file: go-agents/main.go
package main

import (
	"fmt"
	"log"
	"net/http"
	"os"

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

	var db *RouterDB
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

	go StartWorkerPool(nc, 3, db)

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

	if err := r.Run(":8080"); err != nil {
		log.Fatalf("Failed to start server: %v", err)
	}
}
