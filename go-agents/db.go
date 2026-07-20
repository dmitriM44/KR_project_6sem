// file: go-agents/db.go
package main

import (
	"context"
	"log"

	"github.com/jackc/pgx/v5/pgxpool"
)

type Querier interface {
	GetRoutingRule(ctx context.Context, companyOgrn string, docType string) (string, error)
	GetFirstExecutorByRole(ctx context.Context, companyOgrn string, role string) (string, error)
	Close()
}

type PgQuerier struct {
	Conn *pgxpool.Pool
}

func NewRouterDB(databaseURL string) (*PgQuerier, error) {
	pool, err := pgxpool.New(context.Background(), databaseURL)
	if err != nil {
		return nil, err
	}

	if err := pool.Ping(context.Background()); err != nil {
		return nil, err
	}

	log.Println("[db] connected to PostgreSQL")
	return &PgQuerier{Conn: pool}, nil
}

func (db *PgQuerier) Close() {
	if db.Conn != nil {
		db.Conn.Close()
	}
}

func (db *PgQuerier) GetRoutingRule(ctx context.Context, companyOgrn string, docType string) (string, error) {
	var targetUserID *string
	var targetRole string
	var targetPosition *string

	err := db.Conn.QueryRow(ctx,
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
		userID, err := db.getExecutorByPosition(ctx, companyOgrn, *targetPosition)
		if err == nil && userID != "" {
			return userID, nil
		}
	}

	if targetRole != "" {
		return db.GetFirstExecutorByRole(ctx, companyOgrn, targetRole)
	}

	return "", nil
}

func (db *PgQuerier) getExecutorByPosition(ctx context.Context, companyOgrn string, position string) (string, error) {
	var userID string

	err := db.Conn.QueryRow(ctx,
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

func (db *PgQuerier) GetFirstExecutorByRole(ctx context.Context, companyOgrn string, role string) (string, error) {
	var userID string

	err := db.Conn.QueryRow(ctx,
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
