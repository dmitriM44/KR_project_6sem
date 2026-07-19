// file: go-agents/db.go
package main

import (
	"context"
	"log"

	"github.com/jackc/pgx/v5/pgxpool"
)

type RouterDB struct {
	Conn *pgxpool.Pool
}

func NewRouterDB(databaseURL string) (*RouterDB, error) {
	pool, err := pgxpool.New(context.Background(), databaseURL)
	if err != nil {
		return nil, err
	}

	if err := pool.Ping(context.Background()); err != nil {
		return nil, err
	}

	log.Println("[db] connected to PostgreSQL")
	return &RouterDB{Conn: pool}, nil
}

func (db *RouterDB) Close() {
	if db.Conn != nil {
		db.Conn.Close()
	}
}

func (db *RouterDB) GetRoutingRule(companyOgrn string, docType string) (string, error) {
	var targetUserID *string
	var targetRole string
	var targetPosition *string

	err := db.Conn.QueryRow(context.Background(),
		`SELECT target_user_id, target_role, target_position
		 FROM routing_rules
		 WHERE company_ogrn = $1
		   AND doc_type = $2
		   AND is_active = TRUE
		 ORDER BY priority DESC
		 LIMIT 1`,
		companyOgrn, docType,
	).Scan(&targetUserID, &targetRole, &targetPosition)

	if err != nil {
		return "", err
	}

	if targetUserID != nil && *targetUserID != "" {
		return *targetUserID, nil
	}

	if targetPosition != nil && *targetPosition != "" {
		userID, err := db.GetExecutorByPosition(companyOgrn, *targetPosition)
		if err == nil && userID != "" {
			return userID, nil
		}
	}

	if targetRole != "" {
		return db.GetFirstExecutorByRole(companyOgrn, targetRole)
	}

	return "", nil
}

func (db *RouterDB) GetExecutorByPosition(companyOgrn string, position string) (string, error) {
	var userID string

	err := db.Conn.QueryRow(context.Background(),
		`SELECT id
		 FROM users
		 WHERE company_ogrn = $1
		   AND position = $2
		   AND role = 'executor'
		   AND is_active = TRUE
		 LIMIT 1`,
		companyOgrn, position,
	).Scan(&userID)

	if err != nil {
		return "", err
	}

	return userID, nil
}

func (db *RouterDB) GetFirstExecutorByRole(companyOgrn string, role string) (string, error) {
	var userID string

	err := db.Conn.QueryRow(context.Background(),
		`SELECT id
		 FROM users
		 WHERE company_ogrn = $1
		   AND role = $2
		   AND is_active = TRUE
		 LIMIT 1`,
		companyOgrn, role,
	).Scan(&userID)

	if err != nil {
		return "", err
	}

	return userID, nil
}
