
import { Component, OnInit } from '@angular/core';
import { Router } from '@angular/router';
import { CommonModule } from '@angular/common';

import { Auth } from '../../services/auth';
import {
  DashboardData,
  Task,
  Project
} from '../../services/dashboard-data';

@Component({
  selector: 'app-dashboard',
  imports: [CommonModule],
  templateUrl: './dashboard.html',
  styleUrl: './dashboard.css',
})
export class Dashboard implements OnInit {

  tasks: Task[] = [];
  projects: Project[] = [];

  totalTasks = 0;
  inProgressTasks = 0;
  completedTasks = 0;
  totalProjects = 0;

  errorMessage = '';
  isLoading = true;

  constructor(
    private auth: Auth,
    private router: Router,
    private dashboardData: DashboardData
  ) {}

  ngOnInit(): void {
    this.loadDashboard();
  }

  loadDashboard(): void {
    this.dashboardData.getTasks().subscribe({
      next: (tasks) => {
        this.tasks = tasks;
        this.totalTasks = tasks.length;
        this.inProgressTasks = tasks.filter(
          task => task.status === 'in_progress'
        ).length;
        this.completedTasks = tasks.filter(
          task => task.status === 'done'
        ).length;

        this.isLoading = false;
      },
      error: (error) => {
        this.handleError(error);
      }
    });

    this.dashboardData.getProjects().subscribe({
      next: (projects) => {
        this.projects = projects;
        this.totalProjects = projects.length;
      },
      error: (error) => {
        this.handleError(error);
      }
    });
  }

  handleError(error: any): void {
    this.isLoading = false;

    if (error.status === 401) {
      this.auth.logout();
      this.router.navigate(['/']);
      return;
    }

    this.errorMessage = 'לא הצלחנו לטעון את הנתונים מהשרת.';
  }

  logout(): void {
    this.auth.logout();
    this.router.navigate(['/']);
  }
}
